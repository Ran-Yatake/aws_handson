import * as fs from 'fs';
import * as path from 'path';
import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps, Tags } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as cloudwatch from 'aws-cdk-lib/aws-cloudwatch';
import * as cw_actions from 'aws-cdk-lib/aws-cloudwatch-actions';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as events from 'aws-cdk-lib/aws-events';
import * as targets from 'aws-cdk-lib/aws-events-targets';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as sns from 'aws-cdk-lib/aws-sns';
import * as subs from 'aws-cdk-lib/aws-sns-subscriptions';
import * as ssm from 'aws-cdk-lib/aws-ssm';
import * as synthetics from 'aws-cdk-lib/aws-synthetics';

export interface CloudwatchMonitoringStackProps extends StackProps {
  /** サブネットを置く AZ（例: ap-northeast-1a） */
  readonly availabilityZone: string;
  /** インスタンスタイプ（例: t3.micro） */
  readonly instanceType: string;
  /** アラームの通知先のメールアドレス（空なら購読を作らない） */
  readonly alertEmail: string;
  /** true なら詳細モニタリング（1 分ごとの EC2 メトリクス・有料）を有効にする */
  readonly detailedMonitoring: boolean;
  /** true なら Synthetics の canary（5 分ごとの外形監視・有料）を作る */
  readonly createCanary: boolean;
  /** canary のランタイムのバージョン（例: syn-nodejs-puppeteer-19.0） */
  readonly canaryRuntime: string;
}

export class CloudwatchMonitoringStack extends Stack {
  constructor(scope: Construct, id: string, props: CloudwatchMonitoringStackProps) {
    super(scope, id, props);

    // ------------------------------------------------------------
    // ① 共通の設定：名前の先頭とタグ
    // ------------------------------------------------------------
    const project = 'cloudwatch-monitoring';
    Tags.of(this).add('Project', project);
    const customNamespace = 'Yunoka/CDK'; // メトリクスフィルターで作るカスタムメトリクスの名前空間

    // ------------------------------------------------------------
    // ② VPC：教材用の最小の VPC（パブリックサブネット 1 つ・NAT ゲートウェイなし）
    // ------------------------------------------------------------
    const vpc = new ec2.Vpc(this, 'Vpc', {
      vpcName: `${project}-vpc`,
      ipAddresses: ec2.IpAddresses.cidr('10.0.0.0/16'),
      availabilityZones: [props.availabilityZone], // 学習用に AZ は 1 つ（本番は 2 つ以上）
      natGateways: 0,
      subnetConfiguration: [{ name: 'public', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 }],
      restrictDefaultSecurityGroup: false,
    });

    // ------------------------------------------------------------
    // ③ セキュリティグループ：HTTP（80 番）だけ。SSH（22 番）は開けない
    // ------------------------------------------------------------
    const webSg = new ec2.SecurityGroup(this, 'WebSg', {
      vpc,
      securityGroupName: `${project}-web-sg`,
      description: 'Allow HTTP from anywhere (no SSH)',
      allowAllOutbound: true, // CloudWatch・Systems Manager への送信に使う
    });
    webSg.addIngressRule(ec2.Peer.anyIpv4(), ec2.Port.tcp(80), 'HTTP from anywhere');

    // ------------------------------------------------------------
    // ④ IAM ロール：Session Manager ＋ CloudWatch エージェント（メトリクス・ログの送信、設定の読み込み）
    // ------------------------------------------------------------
    const role = new iam.Role(this, 'InstanceRole', {
      roleName: `${project}-ec2-role`,
      assumedBy: new iam.ServicePrincipal('ec2.amazonaws.com'),
      managedPolicies: [
        iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonSSMManagedInstanceCore'),
        // PutMetricData・Logs への書き込み・「AmazonCloudWatch-」で始まる SSM パラメータの読み込み
        iam.ManagedPolicy.fromAwsManagedPolicyName('CloudWatchAgentServerPolicy'),
      ],
    });

    // ------------------------------------------------------------
    // ⑤ ロググループ：保持期間 1 週間。cdk destroy で一緒に消す
    // ------------------------------------------------------------
    const accessLogGroup = new logs.LogGroup(this, 'AccessLogGroup', {
      logGroupName: `/${project}/web/access`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const errorLogGroup = new logs.LogGroup(this, 'ErrorLogGroup', {
      logGroupName: `/${project}/web/error`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ------------------------------------------------------------
    // ⑥ エージェントの設定：コンソール編と同じ JSON を、SSM パラメータストアに置く
    // ------------------------------------------------------------
    // ロググループの名前だけ、CDK 版のもの（/cloudwatch-monitoring/web/...）に置き換える
    const agentConfig = fs
      .readFileSync(path.join(__dirname, '..', '..', 'web', 'cloudwatch-agent-config.json'), 'utf8')
      .split('/yunoka/web/access').join(accessLogGroup.logGroupName)
      .split('/yunoka/web/error').join(errorLogGroup.logGroupName);
    const agentConfigParamName = `AmazonCloudWatch-${project}`; // ポリシーで読めるのは「AmazonCloudWatch-」で始まる名前
    const agentConfigParam = new ssm.StringParameter(this, 'AgentConfig', {
      parameterName: agentConfigParamName,
      description: 'CloudWatch agent config for the Yunoka web server',
      stringValue: agentConfig,
    });

    // ------------------------------------------------------------
    // ⑦ EC2 インスタンス：コンソール編と同じ user data ＋ エージェントのインストールと起動
    // ------------------------------------------------------------
    // コンソール編では Run Command で入れたが、CDK 版では起動のときに user data で入れる
    const script = fs.readFileSync(path.join(__dirname, '..', '..', 'web', 'user-data.sh'), 'utf8');
    const agentCommands = [
      '',
      '# --- CDK 版で追加：CloudWatch エージェントを入れ、SSM パラメータの設定で起動する ---',
      'dnf install -y amazon-cloudwatch-agent',
      `/opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl -a fetch-config -m ec2 -s -c ssm:${agentConfigParamName}`,
      '',
    ].join('\n');
    const instance = new ec2.Instance(this, 'WebServer', {
      instanceName: `${project}-web`,
      vpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC },
      instanceType: new ec2.InstanceType(props.instanceType),
      machineImage: ec2.MachineImage.latestAmazonLinux2023(),
      securityGroup: webSg,
      role,
      userData: ec2.UserData.custom(script + agentCommands),
      userDataCausesReplacement: true,
      requireImdsv2: true,
      detailedMonitoring: props.detailedMonitoring, // 1 分ごとの EC2 メトリクス（有料）
      blockDevices: [
        {
          deviceName: '/dev/xvda',
          volume: ec2.BlockDeviceVolume.ebs(8, {
            volumeType: ec2.EbsDeviceVolumeType.GP3,
            encrypted: true,
            deleteOnTermination: true,
          }),
        },
      ],
    });
    // 設定とロググループができてから、インスタンスを起動する
    instance.node.addDependency(agentConfigParam, accessLogGroup, errorLogGroup);

    // ------------------------------------------------------------
    // ⑧ SNS トピック：アラームとイベントの通知先（メールの購読は確認のクリックが必要）
    // ------------------------------------------------------------
    const topic = new sns.Topic(this, 'AlertTopic', {
      topicName: `${project}-alerts`,
      displayName: 'Yunoka Alerts',
    });
    if (props.alertEmail) {
      topic.addSubscription(new subs.EmailSubscription(props.alertEmail));
    }
    const notify = new cw_actions.SnsAction(topic);

    // ------------------------------------------------------------
    // ⑨ メトリクスフィルター：アクセスログ（JSON）の status が 500 以上の行を数える
    // ------------------------------------------------------------
    const http5xx = new logs.MetricFilter(this, 'Http5xxFilter', {
      logGroup: accessLogGroup,
      filterName: `${project}-5xx`,
      filterPattern: logs.FilterPattern.numberValue('$.status', '>=', 500), // { $.status >= 500 }
      metricNamespace: customNamespace,
      metricName: 'Http5xxCount',
      metricValue: '1',
      defaultValue: 0, // 5xx がない時間は 0 を記録する（グラフが途切れない）
      unit: cloudwatch.Unit.COUNT,
    });

    // ------------------------------------------------------------
    // ⑩ アラーム：CPU 高・5xx 多発・ステータスチェック失敗（自動復旧）
    // ------------------------------------------------------------
    const ec2Metric = (metricName: string, statistic: string) =>
      new cloudwatch.Metric({
        namespace: 'AWS/EC2',
        metricName,
        dimensionsMap: { InstanceId: instance.instanceId },
        statistic,
        period: Duration.minutes(1), // 詳細モニタリングで 1 分ごと
      });

    // ⑩-a CPU 使用率が 1 分平均 70% 以上を 3 回連続 → ALARM
    const cpuAlarm = new cloudwatch.Alarm(this, 'CpuHighAlarm', {
      alarmName: `${project}-cpu-high`,
      alarmDescription: 'Yunoka web CPU >= 70% for 3 minutes',
      metric: ec2Metric('CPUUtilization', 'Average'),
      threshold: 70,
      evaluationPeriods: 3,
      datapointsToAlarm: 3,
      comparisonOperator: cloudwatch.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
      treatMissingData: cloudwatch.TreatMissingData.MISSING,
    });
    cpuAlarm.addAlarmAction(notify);
    cpuAlarm.addOkAction(notify);

    // ⑩-b 5xx が 1 分間に 3 回以上 → ALARM
    const http5xxAlarm = new cloudwatch.Alarm(this, 'Http5xxAlarm', {
      alarmName: `${project}-5xx-high`,
      alarmDescription: 'Yunoka web returned 5xx 3+ times in 1 minute',
      metric: http5xx.metric({ statistic: 'Sum', period: Duration.minutes(1) }),
      threshold: 3,
      evaluationPeriods: 1,
      comparisonOperator: cloudwatch.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
      treatMissingData: cloudwatch.TreatMissingData.NOT_BREACHING, // データなし＝エラーなし
    });
    http5xxAlarm.addAlarmAction(notify);

    // ⑩-c システムのステータスチェック失敗が 2 分続いたら、EC2 を「復旧（recover）」して通知する
    const statusAlarm = new cloudwatch.Alarm(this, 'StatusCheckAlarm', {
      alarmName: `${project}-system-check-recover`,
      alarmDescription: 'Recover the instance when the system status check fails',
      metric: ec2Metric('StatusCheckFailed_System', 'Maximum'),
      threshold: 1,
      evaluationPeriods: 2,
      comparisonOperator: cloudwatch.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
      treatMissingData: cloudwatch.TreatMissingData.MISSING,
    });
    statusAlarm.addAlarmAction(new cw_actions.Ec2Action(cw_actions.Ec2InstanceAction.RECOVER), notify);

    // ⑩-d 複合アラーム：CPU 高 と 5xx 多発 が「両方」ALARM のときだけ ALARM（重大な障害の目印）
    const composite = new cloudwatch.CompositeAlarm(this, 'SiteTroubleAlarm', {
      compositeAlarmName: `${project}-site-trouble`,
      alarmDescription: 'Both CPU high and 5xx high',
      alarmRule: cloudwatch.AlarmRule.allOf(
        cloudwatch.AlarmRule.fromAlarm(cpuAlarm, cloudwatch.AlarmState.ALARM),
        cloudwatch.AlarmRule.fromAlarm(http5xxAlarm, cloudwatch.AlarmState.ALARM),
      ),
    });
    composite.addAlarmAction(notify);

    // ------------------------------------------------------------
    // ⑪ EventBridge：このインスタンスが止まった・消えたら SNS で知らせる
    // ------------------------------------------------------------
    new events.Rule(this, 'Ec2StateRule', {
      ruleName: `${project}-ec2-state`,
      description: 'Notify when the Yunoka web server is stopping/stopped/terminated',
      eventPattern: {
        source: ['aws.ec2'],
        detailType: ['EC2 Instance State-change Notification'],
        detail: {
          'instance-id': [instance.instanceId],
          state: ['stopping', 'stopped', 'shutting-down', 'terminated'],
        },
      },
      targets: [
        new targets.SnsTopic(topic, {
          // 入力トランスフォーマー：イベントの JSON から、読みやすい 1 行のメッセージを作る
          message: events.RuleTargetInput.fromText(
            `[ゆのか温泉ナビ] EC2 ${events.EventField.fromPath('$.detail.instance-id')} の状態が ${events.EventField.fromPath('$.detail.state')} になりました（${events.EventField.time}）`,
          ),
        }),
      ],
    });

    // ------------------------------------------------------------
    // ⑫ ダッシュボード：運用担当が最初に見る 1 枚
    // ------------------------------------------------------------
    const agentMetric = (metricName: string, extra: Record<string, string> = {}) =>
      new cloudwatch.Metric({
        namespace: 'CWAgent',
        metricName,
        dimensionsMap: { InstanceId: instance.instanceId, ...extra },
        statistic: 'Average',
        period: Duration.minutes(1),
      });
    const dashboard = new cloudwatch.Dashboard(this, 'Dashboard', {
      dashboardName: `${project}-ops`,
      defaultInterval: Duration.hours(3),
    });
    dashboard.addWidgets(
      new cloudwatch.TextWidget({
        markdown: '# ゆのか温泉ナビ 運用ダッシュボード\nCPU・メモリ・ディスク・5xx・ログをまとめて見る（CDK 版）',
        width: 24,
        height: 2,
      }),
    );
    dashboard.addWidgets(
      new cloudwatch.AlarmStatusWidget({
        title: 'アラームの状態',
        alarms: [cpuAlarm, http5xxAlarm, statusAlarm, composite],
        width: 24,
        height: 3,
      }),
    );
    dashboard.addWidgets(
      new cloudwatch.GraphWidget({
        title: 'CPU 使用率（%）',
        left: [ec2Metric('CPUUtilization', 'Average')],
        leftAnnotations: [{ value: 70, label: 'アラームのしきい値', color: '#d62728' }],
        width: 8,
      }),
      new cloudwatch.GraphWidget({
        title: 'メモリ・ディスク使用率（%・エージェント）',
        left: [agentMetric('mem_used_percent'), agentMetric('disk_used_percent', { path: '/', fstype: 'xfs' })],
        width: 8,
      }),
      new cloudwatch.GraphWidget({
        title: '5xx の数（1 分ごとの合計）',
        left: [http5xx.metric({ statistic: 'Sum', period: Duration.minutes(1) })],
        width: 8,
      }),
    );
    dashboard.addWidgets(
      new cloudwatch.LogQueryWidget({
        title: '404 が多いパス（上位 10）',
        logGroupNames: [accessLogGroup.logGroupName],
        queryLines: [
          'filter status = 404',
          'stats count(*) as cnt by path',
          'sort cnt desc',
          'limit 10',
        ],
        width: 12,
      }),
      new cloudwatch.LogQueryWidget({
        title: '遅いリクエスト（1 秒以上）',
        logGroupNames: [accessLogGroup.logGroupName],
        queryLines: [
          'fields @timestamp, path, query, status, duration_ms',
          'filter duration_ms >= 1000',
          'sort duration_ms desc',
          'limit 20',
        ],
        width: 12,
      }),
    );

    // ------------------------------------------------------------
    // ⑬ Synthetics canary（任意・有料）：外からサイトを 5 分ごとに開いて確かめる
    // ------------------------------------------------------------
    if (props.createCanary) {
      // 結果（スクリーンショットなど）の置き場。7 日で消し、cdk destroy で中身ごと消す
      const artifacts = new s3.Bucket(this, 'CanaryArtifacts', {
        blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
        enforceSSL: true,
        lifecycleRules: [{ expiration: Duration.days(7) }],
        removalPolicy: RemovalPolicy.DESTROY,
        autoDeleteObjects: true,
      });
      const canary = new synthetics.Canary(this, 'SiteCanary', {
        canaryName: 'yunoka-cdk-top', // 21 文字以内・小文字
        // CDK の定数に最新版がまだ無いことがあるので、名前で指定する（cdk.json の canaryRuntime）
        runtime: new synthetics.Runtime(props.canaryRuntime, synthetics.RuntimeFamily.NODEJS),
        schedule: synthetics.Schedule.rate(Duration.minutes(5)),
        test: synthetics.Test.custom({
          handler: 'index.handler',
          code: synthetics.Code.fromInline(
            fs.readFileSync(path.join(__dirname, '..', 'canary', 'index.js'), 'utf8'),
          ),
        }),
        environmentVariables: { SITE_URL: `http://${instance.instancePublicIp}/` },
        artifactsBucketLocation: { bucket: artifacts },
        successRetentionPeriod: Duration.days(7),
        failureRetentionPeriod: Duration.days(7),
        provisionedResourceCleanup: true, // canary を消したら、裏の Lambda 関数とレイヤーも消す
      });
      const canaryAlarm = new cloudwatch.Alarm(this, 'CanaryAlarm', {
        alarmName: `${project}-canary-failed`,
        alarmDescription: 'Synthetics canary success rate < 100%',
        metric: canary.metricSuccessPercent({ period: Duration.minutes(5) }),
        threshold: 100,
        evaluationPeriods: 1,
        comparisonOperator: cloudwatch.ComparisonOperator.LESS_THAN_THRESHOLD,
        treatMissingData: cloudwatch.TreatMissingData.MISSING,
      });
      canaryAlarm.addAlarmAction(notify);
    }

    // ------------------------------------------------------------
    // ⑭ 出力
    // ------------------------------------------------------------
    new CfnOutput(this, 'InstanceId', { value: instance.instanceId });
    new CfnOutput(this, 'WebsiteUrl', { value: `http://${instance.instancePublicIp}/` });
    new CfnOutput(this, 'DashboardUrl', {
      value: `https://${this.region}.console.aws.amazon.com/cloudwatch/home?region=${this.region}#dashboards/dashboard/${project}-ops`,
    });
    new CfnOutput(this, 'AccessLogGroupName', { value: accessLogGroup.logGroupName });
    new CfnOutput(this, 'TopicArn', { value: topic.topicArn });
  }
}
