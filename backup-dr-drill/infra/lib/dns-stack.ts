import * as path from 'path';
import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps, Tags } from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as route53 from 'aws-cdk-lib/aws-route53';
import { Construct } from 'constructs';

export interface DnsStackProps extends StackProps {
  readonly project: string;
  /** 東京の API のホスト名（xxxx.execute-api.ap-northeast-1.amazonaws.com） */
  readonly primaryApiHost: string;
  /** 大阪の API のホスト名（yyyy.execute-api.ap-northeast-3.amazonaws.com） */
  readonly drApiHost: string;
  /** プローブの Lambda を置く AZ（fromLookup を使わないため名前で指定） */
  readonly availabilityZone: string;
  readonly zoneName: string;
  readonly healthCheckIntervalSeconds: number;
}

/**
 * 切り替えのしくみ（07 章で追加する）。大阪に置く。
 * Route 53 のヘルスチェック + フェイルオーバールーティング（プライベートホストゾーン）+ DNS の確認役の Lambda。
 * 独自ドメインを持っていなくても、VPC の中から「DNS がどちらを指しているか」を観察できる。
 */
export class DnsStack extends Stack {
  constructor(scope: Construct, id: string, props: DnsStackProps) {
    super(scope, id, props);
    const project = props.project;
    Tags.of(this).add('Project', project);
    Tags.of(this).add('DrRole', 'switch');

    // ⑯ 小さな VPC（インターネットにつながらないサブネットだけ。NAT ゲートウェイなし＝時間課金なし）
    const vpc = new ec2.Vpc(this, 'Vpc', {
      vpcName: `${project}-dns-vpc`,
      availabilityZones: [props.availabilityZone],
      natGateways: 0,
      subnetConfiguration: [{ name: 'isolated', subnetType: ec2.SubnetType.PRIVATE_ISOLATED, cidrMask: 24 }],
    });

    // ⑰ プライベートホストゾーン（この VPC の中だけで引ける名前。独自ドメインは不要）
    const zone = new route53.PrivateHostedZone(this, 'Zone', {
      zoneName: props.zoneName,
      vpc,
      comment: 'Minamo DR drill: failover routing practice zone',
    });

    // ⑱ ヘルスチェック：東京の API の /prod/health を世界の 3 か所から見張る
    const healthCheck = new route53.HealthCheck(this, 'PrimaryHealth', {
      type: route53.HealthCheckType.HTTPS,
      fqdn: props.primaryApiHost,
      port: 443,
      resourcePath: '/prod/health',
      enableSNI: true,
      requestInterval: Duration.seconds(props.healthCheckIntervalSeconds),
      failureThreshold: 3,
      // 見張る場所を最小の 3 か所に絞る（Lambda の呼び出しの回数を抑える）
      regions: ['ap-northeast-1', 'ap-southeast-1', 'us-west-2'],
    });
    Tags.of(healthCheck).add('Name', `${project}-primary-api`);

    // ⑲ フェイルオーバーのレコード：ふだんは東京（PRIMARY）、東京が不健全なら大阪（SECONDARY）
    const recordName = `api.${props.zoneName}`;
    new route53.CnameRecord(this, 'PrimaryRecord', {
      zone,
      recordName,
      domainName: props.primaryApiHost,
      ttl: Duration.seconds(10),
      failover: route53.Failover.PRIMARY,
      setIdentifier: 'tokyo-primary',
      healthCheck,
    });
    new route53.CnameRecord(this, 'SecondaryRecord', {
      zone,
      recordName,
      domainName: props.drApiHost,
      ttl: Duration.seconds(10),
      failover: route53.Failover.SECONDARY,
      setIdentifier: 'osaka-secondary',
    });

    // ⑳ DNS の確認役（VPC の中で名前を引き、どちらを指しているかを返す）
    const fnName = `${project}-dns-probe`;
    const logGroup = new logs.LogGroup(this, 'ProbeLogs', {
      logGroupName: `/aws/lambda/${fnName}`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const probe = new lambda.Function(this, 'Probe', {
      functionName: fnName,
      runtime: lambda.Runtime.PYTHON_3_12,
      architecture: lambda.Architecture.ARM_64,
      handler: 'app.handler',
      code: lambda.Code.fromAsset(path.join(__dirname, '..', '..', 'lambda', 'dns_probe'), {
        exclude: ['**/__pycache__', '**/*.pyc'],
      }),
      timeout: Duration.seconds(10),
      memorySize: 128,
      logGroup,
      vpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PRIVATE_ISOLATED },
      environment: { RECORD_NAME: recordName },
      description: 'Resolve the failover record from inside the VPC (DR drill)',
    });

    new CfnOutput(this, 'RecordName', { value: recordName, description: 'フェイルオーバーのレコード名' });
    new CfnOutput(this, 'HostedZoneId', { value: zone.hostedZoneId, description: 'プライベートホストゾーンの ID' });
    new CfnOutput(this, 'HealthCheckId', { value: healthCheck.healthCheckId, description: '東京の API のヘルスチェック' });
    new CfnOutput(this, 'ProbeFunctionName', { value: probe.functionName, description: 'DNS の確認役の Lambda' });
  }
}
