import { CfnOutput, Stack, StackProps, Tags } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as elbv2 from 'aws-cdk-lib/aws-elasticloadbalancingv2';
import * as targets from 'aws-cdk-lib/aws-elasticloadbalancingv2-targets';
import * as iam from 'aws-cdk-lib/aws-iam';
import { Site } from './site';

export const CONNECT_MODES = ['peering', 'tgw', 'privatelink'] as const;
export type ConnectMode = (typeof CONNECT_MODES)[number];

export interface VpcConnectivityStackProps extends StackProps {
  /** つなぎ方。peering（既定・いちばん安い） / tgw / privatelink */
  readonly mode: ConnectMode;
  /** mode=peering のとき、本社 ⇔ 店舗のピアリングも作るか（false なら「推移的に通信できない」を確かめられる） */
  readonly fullMesh: boolean;
  /** mode=tgw のとき、店舗どうしの通信をルートテーブルで分離するか */
  readonly isolateStores: boolean;
  /** すべてのサブネットを置く AZ（例: ap-northeast-1a） */
  readonly availabilityZone: string;
}

export class VpcConnectivityStack extends Stack {
  constructor(scope: Construct, id: string, props: VpcConnectivityStackProps) {
    super(scope, id, props);

    // ------------------------------------------------------------
    // ① 共通の設定：名前の頭・タグ・あかつき物産のアドレス計画（重ならない CIDR）
    // ------------------------------------------------------------
    const project = 'vpc-connectivity';
    Tags.of(this).add('Project', project);
    const allSites = '10.0.0.0/8'; // すべての拠点を含む大きな範囲
    const WEB = ec2.Port.tcp(8080);
    const ADMIN = ec2.Port.tcp(9090);

    // ------------------------------------------------------------
    // ② EC2 用の IAM ロール（Session Manager で入るための権限だけ）
    // ------------------------------------------------------------
    const role = new iam.Role(this, 'Ec2Role', {
      roleName: `${project}-ec2-role`,
      assumedBy: new iam.ServicePrincipal('ec2.amazonaws.com'),
      managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonSSMManagedInstanceCore')],
    });

    // ------------------------------------------------------------
    // ③ 3 つの拠点（VPC + パブリックサブネット + EC2）。作り方は site.ts にまとめてある
    // ------------------------------------------------------------
    const newSite = (siteId: string, name: string, cidr: string, privateIp: string) =>
      new Site(this, siteId, {
        name: `${project}-${name}`, cidr, privateIp, role, availabilityZone: props.availabilityZone,
      });
    const hq = newSite('Hq', 'hq', '10.10.0.0/16', '10.10.0.10');
    const store = newSite('Store', 'store', '10.20.0.0/16', '10.20.0.10');
    const shared = newSite('Shared', 'shared', '10.30.0.0/16', '10.30.0.10');

    // ------------------------------------------------------------
    // ④ セキュリティグループのルール
    //    本社・店舗は、わざと広め（10.0.0.0/8）。「届かない理由がルートである」ことを確かめるため
    // ------------------------------------------------------------
    for (const site of [hq, store]) {
      site.securityGroup.addIngressRule(ec2.Peer.ipv4(allSites), WEB, 'Test page from all sites');
    }
    if (props.mode !== 'privatelink') {
      // 共有サービスは、相手の VPC の CIDR を 1 つずつ許可する。管理画面（9090）は本社からだけ
      shared.securityGroup.addIngressRule(ec2.Peer.ipv4(hq.cidr), WEB, 'Stock service from HQ');
      shared.securityGroup.addIngressRule(ec2.Peer.ipv4(hq.cidr), ADMIN, 'Admin page from HQ only');
      shared.securityGroup.addIngressRule(ec2.Peer.ipv4(store.cidr), WEB, 'Stock service from store 1');
    }

    if (props.mode === 'peering') this.connectWithPeering(project, hq, store, shared, props.fullMesh);
    if (props.mode === 'tgw') {
      // ------------------------------------------------------------
      // ⑥ 2 号店：Transit Gateway のときだけ作る 4 つ目の拠点
      // ------------------------------------------------------------
      const store2 = newSite('Store2', 'store2', '10.21.0.0/16', '10.21.0.10');
      store2.securityGroup.addIngressRule(ec2.Peer.ipv4(allSites), WEB, 'Test page from all sites');
      shared.securityGroup.addIngressRule(ec2.Peer.ipv4(store2.cidr), WEB, 'Stock service from store 2');
      this.connectWithTransitGateway(project, allSites, [hq, shared], [store, store2], props.isolateStores);
      new CfnOutput(this, 'Store2InstanceId', { value: store2.instance.instanceId });
    }
    if (props.mode === 'privatelink') this.connectWithPrivateLink(project, store, shared);

    // ------------------------------------------------------------
    // ⑨ 出力：Session Manager で使うインスタンス ID
    // ------------------------------------------------------------
    new CfnOutput(this, 'Mode', { value: props.mode });
    new CfnOutput(this, 'HqInstanceId', { value: hq.instance.instanceId });
    new CfnOutput(this, 'StoreInstanceId', { value: store.instance.instanceId });
    new CfnOutput(this, 'SharedInstanceId', { value: shared.instance.instanceId });
  }

  // ------------------------------------------------------------
  // ⑤ VPC ピアリング：1 対 1 の接続と、両側のルート（接続そのものは無料）
  //    同じアカウント・同じリージョンなので、承認は CloudFormation が自動で行う
  // ------------------------------------------------------------
  private connectWithPeering(project: string, hq: Site, store: Site, shared: Site, fullMesh: boolean): void {
    const peer = (id: string, name: string, a: Site, b: Site) => {
      const pcx = new ec2.CfnVPCPeeringConnection(this, id, {
        vpcId: a.vpc.vpcId,
        peerVpcId: b.vpc.vpcId,
        tags: [{ key: 'Name', value: `${project}-${name}` }],
      });
      a.routeToPeering(`${id}Go`, b.cidr, pcx);     // 行き
      b.routeToPeering(`${id}Return`, a.cidr, pcx); // 帰り
    };
    peer('PcxHqShared', 'pcx-hq-shared', hq, shared);
    peer('PcxStoreShared', 'pcx-store-shared', store, shared);
    if (fullMesh) peer('PcxHqStore', 'pcx-hq-store', hq, store);
  }

  // ------------------------------------------------------------
  // ⑦ Transit Gateway：ハブ 1 つに全部の VPC をつなぎ、ルートテーブル 2 枚で行き先を分ける
  //    ★ アタッチメントは 1 つごとに時間課金
  // ------------------------------------------------------------
  private connectWithTransitGateway(
    project: string, allSites: string, common: Site[], stores: Site[], isolateStores: boolean,
  ): void {
    const tgw = new ec2.CfnTransitGateway(this, 'Tgw', {
      description: 'Akatsuki Bussan hub',
      defaultRouteTableAssociation: 'disable', // 既定のルートテーブルを使わない（つないだだけで全員が通信できるのを防ぐ）
      defaultRouteTablePropagation: 'disable',
      autoAcceptSharedAttachments: 'disable',
      tags: [{ key: 'Name', value: `${project}-tgw` }],
    });

    // アタッチメントと、VPC 側のルート（10.0.0.0/8 → TGW）
    const attach = (site: Site) => {
      const attachment = new ec2.CfnTransitGatewayVpcAttachment(site, 'TgwAttachment', {
        transitGatewayId: tgw.ref,
        vpcId: site.vpc.vpcId,
        subnetIds: [site.subnet.subnetId],
        tags: [{ key: 'Name', value: `${project}-tgw-${site.node.id.toLowerCase()}` }],
      });
      const route = new ec2.CfnRoute(site, 'ToTgw', {
        routeTableId: site.subnet.routeTable.routeTableId,
        destinationCidrBlock: allSites,
        transitGatewayId: tgw.ref,
      });
      route.addResourceDependency(attachment); // アタッチメントができる前にルートは作れない
      return { name: site.node.id, attachment };
    };
    const commonAtt = common.map(attach);
    const storeAtt = stores.map(attach);

    const routeTable = (id: string, name: string) =>
      new ec2.CfnTransitGatewayRouteTable(this, id, {
        transitGatewayId: tgw.ref,
        tags: [{ key: 'Name', value: `${project}-${name}` }],
      });
    const commonRt = routeTable('CommonRt', 'common-rt');
    const storeRt = routeTable('StoreRt', 'store-rt');

    type Att = ReturnType<typeof attach>;
    const associate = (rt: ec2.CfnTransitGatewayRouteTable, att: Att) =>
      new ec2.CfnTransitGatewayRouteTableAssociation(this, `Assoc${att.name}`, {
        transitGatewayAttachmentId: att.attachment.ref,
        transitGatewayRouteTableId: rt.ref,
      });
    const propagate = (rtName: string, rt: ec2.CfnTransitGatewayRouteTable, att: Att) =>
      new ec2.CfnTransitGatewayRouteTablePropagation(this, `Prop${rtName}${att.name}`, {
        transitGatewayAttachmentId: att.attachment.ref,
        transitGatewayRouteTableId: rt.ref,
      });

    // 関連付け = 「どの表を見るか」（1 つのアタッチメントに 1 枚だけ）
    commonAtt.forEach((a) => associate(commonRt, a));
    storeAtt.forEach((a) => associate(storeRt, a));
    // 伝播 = 「どの表に自分の CIDR を載せるか」（何枚でもよい）
    [...commonAtt, ...storeAtt].forEach((a) => propagate('Common', commonRt, a));
    commonAtt.forEach((a) => propagate('Store', storeRt, a));
    // 店舗の表に店舗を載せなければ、店舗どうしは通信できない
    if (!isolateStores) storeAtt.forEach((a) => propagate('Store', storeRt, a));

    new CfnOutput(this, 'TransitGatewayId', { value: tgw.ref });
  }

  // ------------------------------------------------------------
  // ⑧ PrivateLink：在庫照会（8080）だけを、NLB とエンドポイントサービスで店舗に公開する
  //    ★ NLB とインターフェイスエンドポイントは時間課金。VPC のルートは 1 行も足さない
  // ------------------------------------------------------------
  private connectWithPrivateLink(project: string, store: Site, shared: Site): void {
    const nlbSg = new ec2.SecurityGroup(this, 'NlbSg', {
      vpc: shared.vpc,
      securityGroupName: `${project}-nlb-sg`,
      description: 'NLB: port 80 from store 1 through PrivateLink',
    });
    nlbSg.addIngressRule(ec2.Peer.ipv4(store.cidr), ec2.Port.tcp(80), 'From store 1');
    shared.securityGroup.addIngressRule(nlbSg, ec2.Port.tcp(8080), 'Stock service from NLB');

    const nlb = new elbv2.NetworkLoadBalancer(this, 'Nlb', {
      loadBalancerName: `${project}-nlb`,
      vpc: shared.vpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC },
      internetFacing: false, // 内部向け
      securityGroups: [nlbSg],
    });
    nlb.addListener('Http', { port: 80 }).addTargets('Stock', {
      targetGroupName: `${project}-stock-tg`,
      port: 8080,
      targets: [new targets.InstanceTarget(shared.instance, 8080)],
      healthCheck: { protocol: elbv2.Protocol.TCP },
    });

    const service = new ec2.VpcEndpointService(this, 'StockService', {
      vpcEndpointServiceLoadBalancers: [nlb],
      acceptanceRequired: false, // コンソール編では true（手で承諾）。CDK では自動で承諾
      allowedPrincipals: [new iam.ArnPrincipal(`arn:${this.partition}:iam::${this.account}:root`)],
    });

    const endpointSg = new ec2.SecurityGroup(this, 'EndpointSg', {
      vpc: store.vpc,
      securityGroupName: `${project}-endpoint-sg`,
      description: 'Interface endpoint: port 80 from inside store 1',
    });
    endpointSg.addIngressRule(ec2.Peer.ipv4(store.cidr), ec2.Port.tcp(80), 'From store 1');
    const endpoint = new ec2.InterfaceVpcEndpoint(this, 'StockEndpoint', {
      vpc: store.vpc,
      service: new ec2.InterfaceVpcEndpointService(service.vpcEndpointServiceName, 80),
      subnets: { subnetType: ec2.SubnetType.PUBLIC },
      securityGroups: [endpointSg],
      privateDnsEnabled: false, // 自分のドメインの確認が必要なので使わない
      open: false,              // SG のルールは上で明示した
    });

    endpoint.node.addDependency(service); // 接続の許可ができてからエンドポイントを作る

    new CfnOutput(this, 'EndpointServiceName', { value: service.vpcEndpointServiceName });
    new CfnOutput(this, 'EndpointId', { value: endpoint.vpcEndpointId });
  }
}
