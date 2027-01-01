import * as path from 'path';
import { CfnOutput, Stack, StackProps, Tags } from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as route53 from 'aws-cdk-lib/aws-route53';
import * as s3assets from 'aws-cdk-lib/aws-s3-assets';
import { Construct } from 'constructs';
import { linuxServer } from './linux-server';

/** 2 つの VPC の住所。重なっていると、つなげない */
export const OFFICE_CIDR = '10.50.0.0/16';
export const AWS_CIDR = '10.60.0.0/16';

export class NetworkStack extends Stack {
  readonly officeVpc: ec2.Vpc;
  readonly awsVpc: ec2.Vpc;
  readonly zone: route53.PrivateHostedZone;

  constructor(scope: Construct, id: string, props: StackProps) {
    super(scope, id, props);
    Tags.of(this).add('Project', 'onprem-migration');
    const azs = ['ap-northeast-1a', 'ap-northeast-1c'];

    // ① 「社内」のまね。本物の社内には AWS の VPC はない
    this.officeVpc = new ec2.Vpc(this, 'OfficeVpc', {
      vpcName: 'onprem-migration-office',
      ipAddresses: ec2.IpAddresses.cidr(OFFICE_CIDR),
      availabilityZones: [azs[0]],
      natGateways: 0,
      subnetConfiguration: [{ name: 'office', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 }],
      restrictDefaultSecurityGroup: false,
    });

    // ② 引っ越し先の VPC。データベースと DMS は、インターネットへの道がないサブネットに置く
    this.awsVpc = new ec2.Vpc(this, 'AwsVpc', {
      vpcName: 'onprem-migration-aws',
      ipAddresses: ec2.IpAddresses.cidr(AWS_CIDR),
      availabilityZones: azs,
      natGateways: 0,
      subnetConfiguration: [
        { name: 'app', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 },
        { name: 'data', subnetType: ec2.SubnetType.PRIVATE_ISOLATED, cidrMask: 24 },
      ],
      restrictDefaultSecurityGroup: false,
    });

    // ③ 2 つをつなぐ線（VPC ピアリング）。本番なら、Site-to-Site VPN や Direct Connect にあたる
    const peering = new ec2.CfnVPCPeeringConnection(this, 'Line', {
      vpcId: this.officeVpc.vpcId,
      peerVpcId: this.awsVpc.vpcId,
      tags: [{ key: 'Name', value: 'onprem-migration-line' }],
    });

    // ④ 相手の住所への道を、両方のルートテーブルに書く。片方だけでは、返事が戻れない
    const addRoutes = (name: string, subnets: ec2.ISubnet[], destination: string) =>
      subnets.forEach((subnet, i) => new ec2.CfnRoute(this, `${name}${i}`, {
        routeTableId: subnet.routeTable.routeTableId,
        destinationCidrBlock: destination,
        vpcPeeringConnectionId: peering.ref,
      }));
    addRoutes('OfficeToAws', this.officeVpc.publicSubnets, AWS_CIDR);
    addRoutes('AppToOffice', this.awsVpc.publicSubnets, OFFICE_CIDR);
    addRoutes('DataToOffice', this.awsVpc.isolatedSubnets, OFFICE_CIDR);

    // ⑤ 社内の DNS。両方の VPC から、同じ名前で引ける
    this.zone = new route53.PrivateHostedZone(this, 'Zone', { zoneName: 'asagiri.internal', vpc: this.officeVpc });
    this.zone.addVpc(this.awsVpc);

    // ⑥ 社員のパソコン役。ブラウザの中継と、停止時間の測定に使う。入口（インバウンド）は 1 つも開けない
    const tools = new s3assets.Asset(this, 'OfficeTools', { path: path.join(__dirname, '..', '..', 'app', 'office') });
    const pc = linuxServer(this, 'OfficePc', {
      name: 'onprem-migration-office-pc',
      vpc: this.officeVpc,
      size: ec2.InstanceSize.NANO,
      asset: tools,
      folder: '/opt/office',
    });
    new CfnOutput(this, 'OfficePcId', { value: pc.instanceId });
  }
}
