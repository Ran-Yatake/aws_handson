import { CfnOutput, RemovalPolicy, Stack, StackProps, Tags } from 'aws-cdk-lib';
import * as dms from 'aws-cdk-lib/aws-dms';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as secretsmanager from 'aws-cdk-lib/aws-secretsmanager';
import { Construct } from 'constructs';
import { AwsStack } from './aws-stack';
import { NetworkStack } from './network-stack';

export interface DmsStackProps extends StackProps {
  readonly network: NetworkStack;
  readonly target: AwsStack;
  /** 接続の相手を確かめるための CA 証明書（PEM 形式の文字列） */
  readonly sourceCaPem: string;
  readonly targetCaPem: string;
}

/** データを運ぶ道具。引っ越しが終わったら、このスタックだけを先に消す */
export class DmsStack extends Stack {
  constructor(scope: Construct, id: string, props: DmsStackProps) {
    super(scope, id, props);
    Tags.of(this).add('Project', 'onprem-migration');
    const name = 'onprem-migration-dms';
    const { awsVpc } = props.network;

    // ① レプリケーションインスタンス：移行元から読み、移行先へ書く、運び屋のサーバー
    const sg = new ec2.SecurityGroup(this, 'Sg', { vpc: awsVpc, securityGroupName: name, description: 'DMS replication instance' });
    new ec2.CfnSecurityGroupIngress(this, 'DmsToDb', {
      groupId: props.target.database.connections.securityGroups[0].securityGroupId,
      sourceSecurityGroupId: sg.securityGroupId,
      ipProtocol: 'tcp',
      fromPort: 3306,
      toPort: 3306,
      description: 'MariaDB from DMS',
    });
    const subnets = new dms.CfnReplicationSubnetGroup(this, 'Subnets', {
      replicationSubnetGroupIdentifier: name,
      replicationSubnetGroupDescription: 'Isolated subnets for DMS',
      subnetIds: awsVpc.isolatedSubnets.map((s) => s.subnetId),
    });
    const instance = new dms.CfnReplicationInstance(this, 'Instance', {
      replicationInstanceIdentifier: name,
      replicationInstanceClass: 'dms.t3.small',
      engineVersion: '3.6.1',
      allocatedStorage: 20,
      multiAz: false,
      publiclyAccessible: false, // 省略すると true になるので、必ず書く
      autoMinorVersionUpgrade: false, // 引っ越しの途中で、版が変わらないようにする
      replicationSubnetGroupIdentifier: subnets.ref,
      vpcSecurityGroupIds: [sg.securityGroupId],
    });

    // ② 証明書：移行元は自分で作った CA、移行先は Amazon RDS の CA
    const sourceCa = new dms.CfnCertificate(this, 'SourceCa', { certificateIdentifier: `${name}-source-ca`, certificatePem: props.sourceCaPem });
    const targetCa = new dms.CfnCertificate(this, 'TargetCa', { certificateIdentifier: `${name}-target-ca`, certificatePem: props.targetCaPem });

    // ③ エンドポイント：どこに、だれとして、どう暗号化してつなぐか
    //    パスワードは「デプロイのときに Secrets Manager から取る」という印で、テンプレートには入らない
    const sourceSecret = secretsmanager.Secret.fromSecretNameV2(this, 'SourceSecret', 'onprem-migration/source-dms');
    const source = new dms.CfnEndpoint(this, 'Source', {
      endpointIdentifier: `${name}-source`,
      endpointType: 'source',
      engineName: 'mariadb',
      serverName: 'old-server.asagiri.internal',
      port: 3306,
      username: 'dms_source',
      password: sourceSecret.secretValueFromJson('password').unsafeUnwrap(),
      sslMode: 'verify-ca',
      certificateArn: sourceCa.ref,
    });
    const target = new dms.CfnEndpoint(this, 'Target', {
      endpointIdentifier: `${name}-target`,
      endpointType: 'target',
      engineName: 'mariadb',
      serverName: props.target.database.dbInstanceEndpointAddress,
      port: 3306,
      username: 'dms_target',
      password: props.target.targetDmsSecret.secretValueFromJson('password').unsafeUnwrap(),
      sslMode: 'verify-full',
      certificateArn: targetCa.ref,
      // フルロードは表ごとに並行して進むので、その間だけ外部キーの確認を休む。CDC の前に手で外す（06 章）
      extraConnectionAttributes: 'Initstmt=SET FOREIGN_KEY_CHECKS=0;',
    });

    // ④ タスクのログ。先に作っておくと、保存期間が決まり、スタックと一緒に消える
    const logGroup = new logs.LogGroup(this, 'Logs', {
      logGroupName: `dms-tasks-${name}`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ⑤ タスク：asagiri の全部の表。ただし、捨てると決めた orders_2019_bak は運ばない
    const selection = (ruleId: string, table: string, action: string) => ({
      'rule-type': 'selection', 'rule-id': ruleId, 'rule-name': ruleId,
      'object-locator': { 'schema-name': 'asagiri', 'table-name': table }, 'rule-action': action,
    });
    const task = new dms.CfnReplicationTask(this, 'Task', {
      replicationTaskIdentifier: name,
      migrationType: 'full-load-and-cdc', // いまあるデータを全部運び、そのあとの変更も運び続ける
      replicationInstanceArn: instance.ref,
      sourceEndpointArn: source.ref,
      targetEndpointArn: target.ref,
      tableMappings: JSON.stringify({ rules: [selection('1', '%', 'include'), selection('2', 'orders_2019_bak', 'exclude')] }),
      replicationTaskSettings: JSON.stringify({
        FullLoadSettings: {
          TargetTablePrepMode: 'DO_NOTHING', // 先に作った表の形（インデックス・外部キー）を、そのまま使う
          StopTaskCachedChangesApplied: true, // フルロードのあとで一度止まり、外部キーの設定を戻す時間を作る
        },
        ValidationSettings: { EnableValidation: true },
        Logging: { EnableLogging: true },
      }),
    });
    task.node.addDependency(logGroup);

    new CfnOutput(this, 'TaskArn', { value: task.ref });
    new CfnOutput(this, 'ReplicationInstanceArn', { value: instance.ref });
    new CfnOutput(this, 'SourceEndpointArn', { value: source.ref });
    new CfnOutput(this, 'TargetEndpointArn', { value: target.ref });
  }
}
