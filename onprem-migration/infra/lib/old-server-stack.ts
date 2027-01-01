import * as path from 'path';
import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps, Tags } from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as route53 from 'aws-cdk-lib/aws-route53';
import * as s3assets from 'aws-cdk-lib/aws-s3-assets';
import * as secretsmanager from 'aws-cdk-lib/aws-secretsmanager';
import { Construct } from 'constructs';
import { linuxServer } from './linux-server';
import { AWS_CIDR, NetworkStack, OFFICE_CIDR } from './network-stack';
import { filesBucketName } from './names';

export interface OldServerStackProps extends StackProps {
  readonly network: NetworkStack;
}

/** 社内の古いサーバー：Web アプリ・MariaDB・添付ファイル・夜のバッチが、1 台に全部入っている */
export class OldServerStack extends Stack {
  constructor(scope: Construct, id: string, props: OldServerStackProps) {
    super(scope, id, props);
    Tags.of(this).add('Project', 'onprem-migration');
    const { officeVpc, zone } = props.network;

    // ① アプリ・引っ越しの道具を 1 つにまとめて、サーバーに置く。データは、起動したサーバーの中で作る
    const code = new s3assets.Asset(this, 'App', {
      path: path.join(__dirname, '..', '..', 'app'),
      exclude: ['tests', 'office', '**/__pycache__'],
    });
    const server = linuxServer(this, 'OldServer', {
      name: 'onprem-migration-old-server',
      vpc: officeVpc,
      size: ec2.InstanceSize.SMALL,
      asset: code,
      folder: '/opt/asagiri',
      setup: `bash /opt/asagiri/setup/setup-old.sh ${filesBucketName(this)}`,
      privateIpAddress: '10.50.0.10',
      volumeGb: 10,
    });

    // ② 社内と AWS の VPC からだけ、Web（80）と、DB（3306。AWS 側からだけ）を受け付ける
    for (const cidr of [OFFICE_CIDR, AWS_CIDR]) server.connections.allowFrom(ec2.Peer.ipv4(cidr), ec2.Port.tcp(80), `HTTP from ${cidr}`);
    server.connections.allowFrom(ec2.Peer.ipv4(AWS_CIDR), ec2.Port.tcp(3306), 'MariaDB from AWS side');

    // ③ DMS が使うユーザーのパスワード。Secrets Manager に作らせ、古いサーバーはここから読む（06 章）
    const sourceSecret = new secretsmanager.Secret(this, 'SourceDms', {
      secretName: 'onprem-migration/source-dms',
      description: 'DMS user on the old MariaDB (read only)',
      generateSecretString: {
        secretStringTemplate: JSON.stringify({ username: 'dms_source' }),
        generateStringKey: 'password',
        excludePunctuation: true,
        passwordLength: 24,
      },
      removalPolicy: RemovalPolicy.DESTROY,
    });
    sourceSecret.grantRead(server);

    // ④ CA の証明書を 1 か所に置く権限と、添付ファイルをバケットへ写す権限（07 章）
    server.addToRolePolicy(new iam.PolicyStatement({
      actions: ['ssm:PutParameter'],
      resources: [this.formatArn({ service: 'ssm', resource: 'parameter', resourceName: 'onprem-migration/source/ca-cert' })],
    }));
    const bucketArn = `arn:aws:s3:::${filesBucketName(this)}`;
    server.addToRolePolicy(new iam.PolicyStatement({ actions: ['s3:ListBucket'], resources: [bucketArn] }));
    server.addToRolePolicy(new iam.PolicyStatement({
      actions: ['s3:GetObject', 's3:PutObject'],
      resources: [`${bucketArn}/files/*`, `${bucketArn}/archive/*`],
    }));

    // ⑤ 引っ越しの間も変わらない、サーバーそのものの名前
    new route53.ARecord(this, 'Name', {
      zone,
      recordName: 'old-server',
      target: route53.RecordTarget.fromIpAddresses(server.instancePrivateIp),
      ttl: Duration.seconds(60),
    });
    new CfnOutput(this, 'OldServerId', { value: server.instanceId });
  }
}
