import * as fs from 'fs';
import * as path from 'path';
import { CfnOutput, RemovalPolicy, Stack, StackProps, Tags } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as logs from 'aws-cdk-lib/aws-logs';

export interface VpcNetworkBasicsStackProps extends StackProps {
  /** 使う 2 つの AZ（例: ap-northeast-1a, ap-northeast-1c）。fromLookup を使わないように名前で指定する */
  readonly availabilityZones: string[];
  /** VPC の CIDR（例: 10.0.0.0/16） */
  readonly vpcCidr: string;
  /** true なら NAT ゲートウェイを 1 つ作る（時間課金。既定は false） */
  readonly enableNat: boolean;
}

export class VpcNetworkBasicsStack extends Stack {
  constructor(scope: Construct, id: string, props: VpcNetworkBasicsStackProps) {
    super(scope, id, props);

    // ------------------------------------------------------------
    // ① 共通の設定：リソース名の頭と、すべてのリソースに付けるタグ
    // ------------------------------------------------------------
    const project = 'vpc-network-basics';
    Tags.of(this).add('Project', project);
    const userDataDir = path.join(__dirname, '..', '..', 'userdata');
    const azA = props.availabilityZones[0];

    // ------------------------------------------------------------
    // ② VPC とサブネット（2 つの AZ × パブリック / プライベート、それぞれ /24）
    //    ec2.Vpc は、インターネットゲートウェイ・ルートテーブル・ルートもまとめて作る
    //    サブネットの CIDR は、書いた順に 10.0.0.0/24 → 10.0.1.0/24 → 10.0.2.0/24 → 10.0.3.0/24
    // ------------------------------------------------------------
    const vpc = new ec2.Vpc(this, 'Vpc', {
      vpcName: `${project}-vpc`,
      ipAddresses: ec2.IpAddresses.cidr(props.vpcCidr),
      availabilityZones: props.availabilityZones,
      enableDnsSupport: true,   // DNS 解決（インターフェイスエンドポイントのプライベート DNS に必要）
      enableDnsHostnames: true, // DNS ホスト名（同上。コンソールの「VPC のみ」では既定で無効）
      // ③ NAT ゲートウェイ：enableNat=true のときだけ 1 つ（1 つ目の AZ のパブリックサブネットに置く）
      natGateways: props.enableNat ? 1 : 0,
      subnetConfiguration: [
        { name: 'public', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 },
        {
          name: 'private',
          // NAT があれば「NAT 経由で外へ出られるプライベート」、なければ「外へ出られないプライベート」
          subnetType: props.enableNat ? ec2.SubnetType.PRIVATE_WITH_EGRESS : ec2.SubnetType.PRIVATE_ISOLATED,
          cidrMask: 24,
        },
      ],
      restrictDefaultSecurityGroup: false, // 既定の SG を書き換えるカスタムリソース（Lambda）を作らない
    });

    // ------------------------------------------------------------
    // ④ セキュリティグループ（SG）：Web 用・社内用・エンドポイント用
    // ------------------------------------------------------------
    const webSg = new ec2.SecurityGroup(this, 'WebSg', {
      vpc,
      securityGroupName: `${project}-web-sg`,
      description: 'Web server: HTTP from anywhere (no SSH)',
      allowAllOutbound: true,
    });
    webSg.addIngressRule(ec2.Peer.anyIpv4(), ec2.Port.tcp(80), 'HTTP from internet');

    const staffSg = new ec2.SecurityGroup(this, 'StaffSg', {
      vpc,
      securityGroupName: `${project}-staff-sg`,
      description: 'Staff server: 8080 only from web-sg',
      allowAllOutbound: true,
    });
    // ★ 送信元に「IP アドレス」ではなく「SG」を指定する（Web 用 SG が付いた EC2 からだけ許可）
    staffSg.addIngressRule(webSg, ec2.Port.tcp(8080), 'Staff page from web-sg');

    const endpointSg = new ec2.SecurityGroup(this, 'EndpointSg', {
      vpc,
      securityGroupName: `${project}-endpoint-sg`,
      description: 'Interface endpoints: HTTPS from inside the VPC',
      allowAllOutbound: false,
    });
    endpointSg.addIngressRule(ec2.Peer.ipv4(vpc.vpcCidrBlock), ec2.Port.tcp(443), 'HTTPS from VPC');

    // ------------------------------------------------------------
    // ⑤ インターフェイス型の VPC エンドポイント（Session Manager 用の 3 つ）
    //    ★ 時間課金（1 つ × AZ ごと）。費用を抑えるため、1 つ目の AZ のプライベートサブネットだけに置く
    // ------------------------------------------------------------
    const endpointSubnets: ec2.SubnetSelection = { subnetGroupName: 'private', availabilityZones: [azA] };
    const interfaceServices: Record<string, ec2.InterfaceVpcEndpointAwsService> = {
      Ssm: ec2.InterfaceVpcEndpointAwsService.SSM,
      SsmMessages: ec2.InterfaceVpcEndpointAwsService.SSM_MESSAGES,
      Ec2Messages: ec2.InterfaceVpcEndpointAwsService.EC2_MESSAGES,
    };
    for (const [name, service] of Object.entries(interfaceServices)) {
      vpc.addInterfaceEndpoint(`${name}Endpoint`, {
        service,
        subnets: endpointSubnets,
        securityGroups: [endpointSg],
        privateDnsEnabled: true, // ssm.ap-northeast-1.amazonaws.com などの名前を、エンドポイントの IP に向ける
        open: false,             // SG のルールは上の endpointSg で明示する
      });
    }

    // ------------------------------------------------------------
    // ⑥ ゲートウェイ型の VPC エンドポイント（S3）：無料。プライベートサブネットのルートテーブルにルートを足す
    // ------------------------------------------------------------
    vpc.addGatewayEndpoint('S3Endpoint', {
      service: ec2.GatewayVpcEndpointAwsService.S3,
      subnets: [{ subnetGroupName: 'private' }],
    });

    // ------------------------------------------------------------
    // ⑦ EC2 用の IAM ロール：Session Manager で接続するための最小限のマネージドポリシー
    // ------------------------------------------------------------
    const ec2Role = new iam.Role(this, 'Ec2Role', {
      roleName: `${project}-ec2-role`,
      assumedBy: new iam.ServicePrincipal('ec2.amazonaws.com'),
      managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonSSMManagedInstanceCore')],
    });

    const ami = ec2.MachineImage.latestAmazonLinux2023({ cpuType: ec2.AmazonLinuxCpuType.X86_64 });
    const readUserData = (file: string) =>
      ec2.UserData.custom(fs.readFileSync(path.join(userDataDir, file), 'utf8'));

    // ------------------------------------------------------------
    // ⑧ 公開用の Web サーバー（パブリックサブネット・パブリック IP あり・SSH なし・IMDSv2 必須）
    // ------------------------------------------------------------
    const webInstance = new ec2.Instance(this, 'WebInstance', {
      instanceName: `${project}-web`,
      vpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC, availabilityZones: [azA] },
      associatePublicIpAddress: true, // ★ パブリック IPv4 アドレスは時間課金
      instanceType: ec2.InstanceType.of(ec2.InstanceClass.T3, ec2.InstanceSize.MICRO),
      machineImage: ami,
      securityGroup: webSg,
      role: ec2Role,
      userData: readUserData('web.sh'),
      httpTokens: ec2.HttpTokens.REQUIRED, // IMDSv2 必須
    });

    // ------------------------------------------------------------
    // ⑨ 社内用のサーバー（プライベートサブネット・パブリック IP なし）
    // ------------------------------------------------------------
    const staffInstance = new ec2.Instance(this, 'StaffInstance', {
      instanceName: `${project}-staff`,
      vpc,
      vpcSubnets: { subnetGroupName: 'private', availabilityZones: [azA] },
      instanceType: ec2.InstanceType.of(ec2.InstanceClass.T3, ec2.InstanceSize.MICRO),
      machineImage: ami,
      securityGroup: staffSg,
      role: ec2Role,
      userData: readUserData('staff.sh'),
      httpTokens: ec2.HttpTokens.REQUIRED,
    });

    // ------------------------------------------------------------
    // ⑩ VPC フローログ：VPC 全体の通信の記録（許可 / 拒否）を CloudWatch Logs へ
    // ------------------------------------------------------------
    const flowLogGroup = new logs.LogGroup(this, 'FlowLogGroup', {
      logGroupName: `/${project}/flow-logs`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    new ec2.FlowLog(this, 'FlowLog', {
      flowLogName: `${project}-flow-log`,
      resourceType: ec2.FlowLogResourceType.fromVpc(vpc),
      destination: ec2.FlowLogDestination.toCloudWatchLogs(flowLogGroup), // 書き込み用の IAM ロールも自動で作る
      trafficType: ec2.FlowLogTrafficType.ALL,
      maxAggregationInterval: ec2.FlowLogMaxAggregationInterval.ONE_MINUTE,
    });

    // ------------------------------------------------------------
    // ⑪ 出力：ブラウザで開く URL、Session Manager で使うインスタンス ID など
    // ------------------------------------------------------------
    new CfnOutput(this, 'WebUrl', { value: `http://${webInstance.instancePublicIp}/` });
    new CfnOutput(this, 'WebInstanceId', { value: webInstance.instanceId });
    new CfnOutput(this, 'StaffInstanceId', { value: staffInstance.instanceId });
    new CfnOutput(this, 'StaffPrivateIp', { value: staffInstance.instancePrivateIp });
    new CfnOutput(this, 'VpcId', { value: vpc.vpcId });
    new CfnOutput(this, 'FlowLogGroupName', { value: flowLogGroup.logGroupName });
    new CfnOutput(this, 'NatEnabled', { value: String(props.enableNat) });
  }
}
