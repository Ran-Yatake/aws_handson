import * as fs from 'fs';
import * as path from 'path';
import { CfnOutput, Duration, Stack, StackProps, Tags } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as cloudwatch from 'aws-cdk-lib/aws-cloudwatch';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as route53 from 'aws-cdk-lib/aws-route53';
import * as targets from 'aws-cdk-lib/aws-route53-targets';

export interface PrivateDnsStackProps extends StackProps {
  /** サブネットを置く AZ（例: ap-northeast-1a） */
  readonly availabilityZone: string;
  /** VPC の CIDR */
  readonly vpcCidr: string;
  /** プライベートホストゾーンの名前（この VPC の中だけで有効） */
  readonly zoneName: string;
  /** 加重ルーティングで、新しいサイト（green）に振り分ける重み（0〜100）。残りが blue */
  readonly greenWeight: number;
}

/** A コース：ドメインを買わずに、VPC の中だけで Route 53 を体験する */
export class PrivateDnsStack extends Stack {
  constructor(scope: Construct, id: string, props: PrivateDnsStackProps) {
    super(scope, id, props);

    if (!Number.isInteger(props.greenWeight) || props.greenWeight < 0 || props.greenWeight > 100) {
      throw new Error('greenWeight は 0〜100 の整数にしてください');
    }

    // ------------------------------------------------------------
    // ① 共通の設定：名前の先頭とタグ
    // ------------------------------------------------------------
    const project = 'route53-acm-https';
    Tags.of(this).add('Project', project);

    // ------------------------------------------------------------
    // ② VPC：パブリックサブネット 1 つ。DNS の 2 つの設定を有効にする
    // ------------------------------------------------------------
    const vpc = new ec2.Vpc(this, 'Vpc', {
      vpcName: `${project}-vpc`,
      ipAddresses: ec2.IpAddresses.cidr(props.vpcCidr),
      availabilityZones: [props.availabilityZone], // 学習用に AZ は 1 つ（本番は 2 つ以上）
      natGateways: 0, // NAT ゲートウェイは時間課金なので作らない
      enableDnsSupport: true, // ★ プライベートホストゾーンには、
      enableDnsHostnames: true, // ★ この 2 つがどちらも必要
      subnetConfiguration: [{ name: 'public', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 }],
      restrictDefaultSecurityGroup: false, // 補助の Lambda を作らないため（既定の SG は使わない）
    });

    // ------------------------------------------------------------
    // ③ 確認用の EC2：dig を打つ場所。受信のルールは 1 つもなし、Session Manager でつなぐ
    // ------------------------------------------------------------
    const sg = new ec2.SecurityGroup(this, 'ClientSg', {
      vpc,
      securityGroupName: `${project}-client-sg`,
      description: 'DNS client (no inbound rules)',
      allowAllOutbound: true,
    });
    const role = new iam.Role(this, 'ClientRole', {
      roleName: `${project}-client-role`,
      assumedBy: new iam.ServicePrincipal('ec2.amazonaws.com'),
      managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonSSMManagedInstanceCore')],
    });
    const script = fs.readFileSync(path.join(__dirname, '..', '..', 'web', 'user-data.sh'), 'utf8').replace(/\r\n/g, '\n');
    const client = new ec2.Instance(this, 'Client', {
      instanceName: `${project}-client`,
      vpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC },
      instanceType: new ec2.InstanceType('t3.micro'),
      machineImage: ec2.MachineImage.latestAmazonLinux2023(),
      securityGroup: sg,
      role,
      userData: ec2.UserData.custom(script),
      requireImdsv2: true,
      blockDevices: [
        { deviceName: '/dev/xvda', volume: ec2.BlockDeviceVolume.ebs(8, { volumeType: ec2.EbsDeviceVolumeType.GP3, encrypted: true }) },
      ],
    });

    // ------------------------------------------------------------
    // ④ プライベートホストゾーン：この VPC の中だけで有効な DNS
    // ------------------------------------------------------------
    const zone = new route53.PrivateHostedZone(this, 'Zone', {
      zoneName: props.zoneName,
      vpc,
      comment: 'Yamabiko campsite private zone (for learning)',
    });

    // ------------------------------------------------------------
    // ⑤ 基本のレコード：A・CNAME・TXT と、ゾーンの頂点のエイリアス
    // ------------------------------------------------------------
    const www = new route53.ARecord(this, 'Www', {
      zone,
      recordName: 'www',
      target: route53.RecordTarget.fromIpAddresses(client.instancePrivateIp),
      ttl: Duration.seconds(60),
    });
    new route53.CnameRecord(this, 'Reserve', {
      zone,
      recordName: 'reserve',
      domainName: `www.${props.zoneName}`,
      ttl: Duration.seconds(300),
    });
    new route53.TxtRecord(this, 'Info', {
      zone,
      recordName: 'info',
      values: ['Yamabiko campsite (fictional)'],
      ttl: Duration.seconds(300),
    });
    // ★ 頂点（yamabiko.example.com そのもの）には CNAME を作れないが、エイリアスなら作れる
    new route53.ARecord(this, 'ApexAlias', {
      zone,
      target: route53.RecordTarget.fromAlias(new targets.Route53RecordTarget(www)),
    });

    // ------------------------------------------------------------
    // ⑥ 加重：新しいサイトに少しだけ流す
    // ------------------------------------------------------------
    const short = Duration.seconds(1); // 実験の結果がすぐ変わるように、とても短くする（本番は 60 秒など）
    const blueGreen = [
      { id: 'Blue', name: 'blue', ip: '10.20.1.11', weight: 100 - props.greenWeight },
      { id: 'Green', name: 'green', ip: '10.20.1.12', weight: props.greenWeight },
    ];
    for (const r of blueGreen) {
      new route53.ARecord(this, `Weighted${r.id}`, {
        zone,
        recordName: 'new',
        target: route53.RecordTarget.fromIpAddresses(r.ip),
        ttl: short,
        weight: r.weight,
        setIdentifier: r.name,
      });
    }

    // ------------------------------------------------------------
    // ⑦ レイテンシー：いちばん速く届くリージョンの答えを返す
    // ------------------------------------------------------------
    for (const r of [{ region: 'ap-northeast-1', ip: '10.20.2.11' }, { region: 'us-east-1', ip: '10.30.2.11' }]) {
      new route53.ARecord(this, `Latency-${r.region}`, {
        zone,
        recordName: 'tour',
        target: route53.RecordTarget.fromIpAddresses(r.ip),
        ttl: short,
        region: r.region,
        setIdentifier: r.region,
      });
    }

    // ------------------------------------------------------------
    // ⑧ 位置情報：日本からの問い合わせと、それ以外（デフォルト）
    // ------------------------------------------------------------
    new route53.ARecord(this, 'GeoJapan', {
      zone,
      recordName: 'guide',
      target: route53.RecordTarget.fromIpAddresses('10.20.3.11'),
      ttl: short,
      geoLocation: route53.GeoLocation.country('JP'),
      setIdentifier: 'japan',
    });
    new route53.ARecord(this, 'GeoDefault', {
      zone,
      recordName: 'guide',
      target: route53.RecordTarget.fromIpAddresses('10.30.3.11'),
      ttl: short,
      geoLocation: route53.GeoLocation.default(), // ★ 忘れると、日本以外は「答えなし」になる
      setIdentifier: 'default',
    });

    // ------------------------------------------------------------
    // ⑨ 複数値回答：健康なものを最大 8 個まで返す
    // ------------------------------------------------------------
    for (const n of [1, 2, 3]) {
      new route53.ARecord(this, `Multi${n}`, {
        zone,
        recordName: 'map',
        target: route53.RecordTarget.fromIpAddresses(`10.20.4.1${n}`),
        ttl: short,
        multiValueAnswer: true,
        setIdentifier: `map-${n}`,
      });
    }

    // ------------------------------------------------------------
    // ⑩ ヘルスチェック：CloudWatch アラームのデータを見て、健康かどうかを決める
    // ------------------------------------------------------------
    // Route 53 のふつうのヘルスチェッカーは VPC の外にいるので、プライベート IP は直接見張れない
    const namespace = 'YamabikoCdk';
    const alarm = new cloudwatch.Alarm(this, 'DeskAlarm', {
      alarmName: `${project}-desk-alarm`,
      alarmDescription: 'Front desk server is unhealthy when DeskHealthy < 1',
      metric: new cloudwatch.Metric({ namespace, metricName: 'DeskHealthy', statistic: 'Minimum', period: Duration.minutes(1) }),
      threshold: 1,
      comparisonOperator: cloudwatch.ComparisonOperator.LESS_THAN_THRESHOLD,
      evaluationPeriods: 1,
    });
    const healthCheck = new route53.HealthCheck(this, 'DeskHealth', {
      type: route53.HealthCheckType.CLOUDWATCH_METRIC,
      alarmIdentifier: { name: alarm.alarmName, region: this.region },
      insufficientDataHealthStatus: route53.InsufficientDataHealthStatusEnum.LAST_KNOWN_STATUS,
    });
    Tags.of(healthCheck).add('Name', `${project}-desk-health`);

    // ------------------------------------------------------------
    // ⑪ フェイルオーバー：受付サーバーが不健康なら「お休み中」のサーバーへ
    // ------------------------------------------------------------
    new route53.ARecord(this, 'DeskPrimary', {
      zone,
      recordName: 'desk',
      target: route53.RecordTarget.fromIpAddresses('10.20.5.11'),
      ttl: short,
      failover: route53.Failover.PRIMARY,
      healthCheck,
      setIdentifier: 'primary',
    });
    new route53.ARecord(this, 'DeskSecondary', {
      zone,
      recordName: 'desk',
      target: route53.RecordTarget.fromIpAddresses('10.20.5.99'),
      ttl: short,
      failover: route53.Failover.SECONDARY,
      setIdentifier: 'secondary',
    });

    // ------------------------------------------------------------
    // ⑫ 出力
    // ------------------------------------------------------------
    new CfnOutput(this, 'ClientInstanceId', { value: client.instanceId });
    new CfnOutput(this, 'PrivateZoneId', { value: zone.hostedZoneId });
    new CfnOutput(this, 'MakeDeskUnhealthyCommand', {
      value: `aws cloudwatch put-metric-data --region ${this.region} --namespace ${namespace} --metric-name DeskHealthy --value 0`,
    });
  }
}
