import * as fs from 'fs';
import * as path from 'path';
import { Tags } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as iam from 'aws-cdk-lib/aws-iam';

export interface SiteProps {
  /** 名前の頭（例: vpc-connectivity-hq） */
  readonly name: string;
  /** VPC の CIDR（/16）。ほかの拠点と重ねない */
  readonly cidr: string;
  /** EC2 のプライベート IP（固定。サブネットは CIDR の先頭の /24） */
  readonly privateIp: string;
  readonly availabilityZone: string;
  readonly role: iam.IRole;
}

/** 1 つの拠点 = VPC 1 つ + パブリックサブネット 1 つ + 確認用の EC2 1 台 */
export class Site extends Construct {
  readonly vpc: ec2.Vpc;
  readonly subnet: ec2.ISubnet;
  readonly securityGroup: ec2.SecurityGroup;
  readonly instance: ec2.Instance;
  readonly cidr: string;

  constructor(scope: Construct, id: string, props: SiteProps) {
    super(scope, id);
    this.cidr = props.cidr;

    // VPC（NAT ゲートウェイなし・パブリックサブネット 1 つだけ）
    this.vpc = new ec2.Vpc(this, 'Vpc', {
      vpcName: `${props.name}-vpc`,
      ipAddresses: ec2.IpAddresses.cidr(props.cidr),
      availabilityZones: [props.availabilityZone],
      natGateways: 0,
      subnetConfiguration: [{ name: 'public', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 }],
      restrictDefaultSecurityGroup: false, // 既定の SG を書き換えるカスタムリソース（Lambda）を作らない
    });
    this.subnet = this.vpc.publicSubnets[0];

    // SG：インターネットからの受信は 1 つも許可しない（許可は、スタックの側で足す）
    this.securityGroup = new ec2.SecurityGroup(this, 'Sg', {
      vpc: this.vpc,
      securityGroupName: `${props.name}-sg`,
      description: 'Test server: no inbound from the internet',
      allowAllOutbound: true,
    });

    // EC2：Session Manager で入る。パブリック IP は「外へ出る」ためだけに使う（時間課金）
    this.instance = new ec2.Instance(this, 'Instance', {
      instanceName: `${props.name}-ec2`,
      vpc: this.vpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC },
      associatePublicIpAddress: true,
      privateIpAddress: props.privateIp,
      instanceType: ec2.InstanceType.of(ec2.InstanceClass.T3, ec2.InstanceSize.MICRO),
      machineImage: ec2.MachineImage.latestAmazonLinux2023({ cpuType: ec2.AmazonLinuxCpuType.X86_64 }),
      securityGroup: this.securityGroup,
      role: props.role,
      userData: ec2.UserData.custom(
        fs.readFileSync(path.join(__dirname, '..', '..', 'userdata', 'site.sh'), 'utf8').replace(/\r\n/g, '\n'),
      ),
      httpTokens: ec2.HttpTokens.REQUIRED, // IMDSv2 必須
    });
    Tags.of(this).add('Site', props.name);
  }

  /** この拠点のサブネットのルートテーブルに、ピアリングへのルートを足す */
  routeToPeering(id: string, destination: string, peering: ec2.CfnVPCPeeringConnection): void {
    new ec2.CfnRoute(this, id, {
      routeTableId: this.subnet.routeTable.routeTableId,
      destinationCidrBlock: destination,
      vpcPeeringConnectionId: peering.ref,
    });
  }
}
