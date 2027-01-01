import { Stack } from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as s3assets from 'aws-cdk-lib/aws-s3-assets';
import { Construct } from 'constructs';

export interface LinuxServerProps {
  readonly name: string;
  readonly vpc: ec2.IVpc;
  readonly size: ec2.InstanceSize;
  /** サーバーに置くファイル一式と、その置き場所 */
  readonly asset: s3assets.Asset;
  readonly folder: string;
  /** ファイルを置いたあとに動かす命令 */
  readonly setup?: string;
  readonly privateIpAddress?: string;
  readonly volumeGb?: number;
}

/**
 * この教材のサーバーに共通の形：Amazon Linux 2023・Arm・IMDSv2 必須・キーペアなし・
 * ディスクの暗号化・Session Manager で入る。外からの入口は、呼び出し側が必要な分だけ開ける
 */
export function linuxServer(scope: Construct, id: string, props: LinuxServerProps): ec2.Instance {
  const role = new iam.Role(scope, `${id}Role`, {
    assumedBy: new iam.ServicePrincipal('ec2.amazonaws.com'),
    managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonSSMManagedInstanceCore')],
  });
  props.asset.grantRead(role);

  const userData = ec2.UserData.forLinux();
  userData.addCommands(
    'set -euxo pipefail',
    'exec > >(tee -a /var/log/onprem-setup.log) 2>&1',
    `export AWS_DEFAULT_REGION=${Stack.of(scope).region}`,
    `mkdir -p ${props.folder}`,
    `aws s3 cp ${props.asset.s3ObjectUrl} /tmp/files.zip`,
    `python3 -m zipfile -e /tmp/files.zip ${props.folder}`,
    // Windows で改行が CRLF に変わっていても動くように、LF にそろえる
    `find ${props.folder} -type f \\( -name '*.sh' -o -name '*.py' -o -name '*.sql' \\) -exec sed -i 's/\\r$//' {} +`,
    ...(props.setup ? [props.setup] : []),
  );

  return new ec2.Instance(scope, id, {
    instanceName: props.name,
    vpc: props.vpc,
    vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC },
    associatePublicIpAddress: true,
    securityGroup: new ec2.SecurityGroup(scope, `${id}Sg`, { vpc: props.vpc, securityGroupName: props.name, description: props.name }),
    privateIpAddress: props.privateIpAddress,
    role,
    instanceType: ec2.InstanceType.of(ec2.InstanceClass.T4G, props.size),
    machineImage: ec2.MachineImage.latestAmazonLinux2023({ cpuType: ec2.AmazonLinuxCpuType.ARM_64 }),
    requireImdsv2: true,
    userData,
    blockDevices: [{
      deviceName: '/dev/xvda',
      volume: ec2.BlockDeviceVolume.ebs(props.volumeGb ?? 8, { volumeType: ec2.EbsDeviceVolumeType.GP3, encrypted: true }),
    }],
  });
}
