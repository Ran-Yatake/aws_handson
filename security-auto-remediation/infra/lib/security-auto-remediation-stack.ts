import * as path from 'path';
import { Aws, CfnOutput, Duration, RemovalPolicy, Stack, StackProps, Tags } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as config from 'aws-cdk-lib/aws-config';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as events from 'aws-cdk-lib/aws-events';
import * as targets from 'aws-cdk-lib/aws-events-targets';
import * as guardduty from 'aws-cdk-lib/aws-guardduty';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as securityhub from 'aws-cdk-lib/aws-securityhub';
import * as sns from 'aws-cdk-lib/aws-sns';
import * as subs from 'aws-cdk-lib/aws-sns-subscriptions';
import * as sfn from 'aws-cdk-lib/aws-stepfunctions';
import * as tasks from 'aws-cdk-lib/aws-stepfunctions-tasks';

export interface SecurityAutoRemediationStackProps extends StackProps {
  /** ダミー EC2 を置く AZ（fromLookup を使わないように、名前で指定する） */
  readonly availabilityZone: string;
  /** 通知先のメールアドレス（空なら、メールの購読を作らない） */
  readonly notifyEmail: string;
  /** GuardDuty をこのスタックで有効にするか（すでに有効なら false） */
  readonly enableGuardDuty: boolean;
  /** Config のレコーダーをこのスタックで作るか（すでにあるなら false） */
  readonly enableConfigRecorder: boolean;
  /** Security Hub CSPM をこのスタックで有効にするか（すでに有効なら false） */
  readonly enableSecurityHub: boolean;
  /** 承認付き修復の練習用に、ダミーの EC2 を作るか */
  readonly createDummyInstance: boolean;
  /** true なら、自動修復・隔離を「やったつもり」で止める（記録と通知だけ） */
  readonly dryRun: boolean;
  /** 承認を待つ時間（分）。過ぎたら「隔離しない」で終わる */
  readonly approvalTimeoutMinutes: number;
}

export class SecurityAutoRemediationStack extends Stack {
  constructor(scope: Construct, id: string, props: SecurityAutoRemediationStackProps) {
    super(scope, id, props);

    // ------------------------------------------------------------
    // ① 共通の設定：教材のリソースの目印（タグ）と、訓練用のイベントの source
    // ------------------------------------------------------------
    const project = 'security-auto-remediation';
    const tagKey = 'Project';
    const tagValue = project;
    // ★ このスタックが作るリソースすべてに Project=security-auto-remediation を付ける。
    //   自動修復は「このタグが付いたリソースだけ」を直す（安全装置）。
    Tags.of(this).add(tagKey, tagValue);
    // 模擬の検出結果（本物と区別するための独自の source。"aws." で始まる source は PutEvents で使えない）
    const drillSource = 'hakoniwa.security-drill';
    const lambdaDir = path.join(__dirname, '..', '..', 'lambda');

    // ------------------------------------------------------------
    // ② 通知：SNS トピックとメールの購読
    // ------------------------------------------------------------
    const topic = new sns.Topic(this, 'AlertTopic', {
      topicName: `${project}-alerts`,
      displayName: 'Hakoniwa Security Alerts',
      enforceSSL: true,
    });
    if (props.notifyEmail) {
      // デプロイ後に「Subscription Confirmation」のメールが届くので、リンクを押して購読を確定する
      topic.addSubscription(new subs.EmailSubscription(props.notifyEmail));
    }

    // ------------------------------------------------------------
    // ③ 監査ログ：DynamoDB（だれが・いつ・何を・どう対処したか）
    // ------------------------------------------------------------
    const auditTable = new dynamodb.TableV2(this, 'AuditTable', {
      tableName: `${project}-audit`,
      partitionKey: { name: 'pk', type: dynamodb.AttributeType.STRING },
      sortKey: { name: 'sk', type: dynamodb.AttributeType.STRING },
      billing: dynamodb.Billing.onDemand(),
      timeToLiveAttribute: 'expiresAt', // 承認待ちの記録・重複チェックの印は自動で消える
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ------------------------------------------------------------
    // ④ 練習用のリソース：設定ミスを「わざと」作る相手（02〜05 章の break.py が使う）
    // ------------------------------------------------------------
    // VPC：インターネットにつながらない（isolated）サブネットだけ。NAT ゲートウェイ・IGW なし
    const vpc = new ec2.Vpc(this, 'Vpc', {
      vpcName: `${project}-vpc`,
      ipAddresses: ec2.IpAddresses.cidr('10.40.0.0/24'),
      availabilityZones: [props.availabilityZone],
      natGateways: 0,
      subnetConfiguration: [{ name: 'isolated', subnetType: ec2.SubnetType.PRIVATE_ISOLATED, cidrMask: 26 }],
    });

    // 練習用のセキュリティグループ（何にも付けない。break.py が 0.0.0.0/0 の 22 番を足す）
    const practiceSg = new ec2.SecurityGroup(this, 'PracticeSg', {
      vpc,
      securityGroupName: `${project}-practice`,
      description: 'Practice SG for the drill (no instances attached)',
      allowAllOutbound: false,
    });

    // 練習用の S3 バケット（中身は空。公開するデータは置かない）
    const practiceBucket = new s3.Bucket(this, 'PracticeBucket', {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL, // break.py がこれを外し、自動修復が戻す
      encryption: s3.BucketEncryption.S3_MANAGED,
      enforceSSL: true,
      removalPolicy: RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });

    // 練習用の IAM ユーザー（権限なし・パスワードなし。break.py がアクセスキーと「すべて拒否」のポリシーを付ける）
    const practiceUser = new iam.User(this, 'PracticeUser', {
      userName: `${project}-practice-user`,
    });

    // ------------------------------------------------------------
    // ⑤ ダミーの EC2 と隔離用のセキュリティグループ（07 章の承認付き修復の相手）
    // ------------------------------------------------------------
    // 隔離用 SG：入ってくる通信も出ていく通信も、すべて許可しない
    const quarantineSg = new ec2.SecurityGroup(this, 'QuarantineSg', {
      vpc,
      securityGroupName: `${project}-quarantine`,
      description: 'Quarantine SG: no inbound, no outbound',
      allowAllOutbound: false,
    });
    let dummyInstance: ec2.Instance | undefined;
    if (props.createDummyInstance) {
      const dummySg = new ec2.SecurityGroup(this, 'DummySg', {
        vpc,
        securityGroupName: `${project}-dummy-web`,
        description: 'Normal SG of the dummy instance (no inbound)',
        allowAllOutbound: true,
      });
      dummyInstance = new ec2.Instance(this, 'DummyInstance', {
        instanceName: `${project}-dummy`,
        vpc,
        vpcSubnets: { subnetType: ec2.SubnetType.PRIVATE_ISOLATED },
        instanceType: new ec2.InstanceType('t4g.nano'), // ★ いちばん小さい Graviton。停止しておけば EBS の分だけ
        machineImage: ec2.MachineImage.latestAmazonLinux2023({ cpuType: ec2.AmazonLinuxCpuType.ARM_64 }),
        securityGroup: dummySg,
        associatePublicIpAddress: false, // パブリック IP なし
        requireImdsv2: true,
        blockDevices: [{
          deviceName: '/dev/xvda',
          volume: ec2.BlockDeviceVolume.ebs(8, { volumeType: ec2.EbsDeviceVolumeType.GP3, encrypted: true, deleteOnTermination: true }),
        }],
      });
      // 削除のとき、インスタンスを先に消してから隔離用 SG を消す（隔離中だと SG が使用中で消せないため）
      dummyInstance.node.addDependency(quarantineSg);
    }

    // ------------------------------------------------------------
    // ⑥ AWS Config：記録する範囲を「3 種類のリソース」に絞ったレコーダー（enableConfigRecorder）
    // ------------------------------------------------------------
    let configReady: Construct | undefined;
    if (props.enableConfigRecorder) {
      const configBucket = new s3.Bucket(this, 'ConfigBucket', {
        blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
        encryption: s3.BucketEncryption.S3_MANAGED,
        enforceSSL: true,
        removalPolicy: RemovalPolicy.DESTROY,
        autoDeleteObjects: true,
        lifecycleRules: [{ expiration: Duration.days(30) }],
      });
      const configRole = new iam.Role(this, 'ConfigRole', {
        roleName: `${project}-config`,
        assumedBy: new iam.ServicePrincipal('config.amazonaws.com'),
        managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('service-role/AWS_ConfigRole')],
      });
      configBucket.grantPut(configRole);
      configRole.addToPolicy(new iam.PolicyStatement({ actions: ['s3:GetBucketAcl'], resources: [configBucket.bucketArn] }));

      const recorder = new config.CfnConfigurationRecorder(this, 'Recorder', {
        name: `${project}-recorder`,
        roleArn: configRole.roleArn,
        recordingGroup: {
          allSupported: false,
          includeGlobalResourceTypes: false,
          // ★ 記録するのは、この 3 種類だけ（記録した構成の変更の数で費用がかかるため）
          resourceTypes: ['AWS::EC2::SecurityGroup', 'AWS::S3::Bucket', 'AWS::IAM::User'],
          recordingStrategy: { useOnly: 'INCLUSION_BY_RESOURCE_TYPES' },
        },
        recordingMode: { recordingFrequency: 'CONTINUOUS' },
      });
      const channel = new config.CfnDeliveryChannel(this, 'DeliveryChannel', {
        name: `${project}-channel`,
        s3BucketName: configBucket.bucketName,
      });
      channel.node.addDependency(recorder); // レコーダー → 配信チャネルの順に作る（そろうと記録が始まる）
      configReady = channel;
    }

    // ------------------------------------------------------------
    // ⑦ Config のマネージドルール（教材のタグが付いたリソースだけを評価する）
    // ------------------------------------------------------------
    const ruleScope = config.RuleScope.fromTag(tagKey, tagValue);
    const ruleNames = {
      ssh: `${project}-restricted-ssh`,
      s3Bpa: `${project}-s3-bucket-level-public-access`,
      s3Read: `${project}-s3-public-read`,
      iamUser: `${project}-iam-user-no-policies`,
    };
    const rules = [
      new config.ManagedRule(this, 'RuleRestrictedSsh', {
        configRuleName: ruleNames.ssh,
        identifier: config.ManagedRuleIdentifiers.EC2_SECURITY_GROUPS_INCOMING_SSH_DISABLED,
        description: '0.0.0.0/0 から 22 番（SSH）に入れるセキュリティグループを見つける',
        ruleScope,
      }),
      new config.ManagedRule(this, 'RuleS3BucketLevelPublicAccess', {
        configRuleName: ruleNames.s3Bpa,
        identifier: config.ManagedRuleIdentifiers.S3_BUCKET_LEVEL_PUBLIC_ACCESS_PROHIBITED,
        description: 'バケットのパブリックアクセスブロックが外れているバケットを見つける',
        ruleScope,
      }),
      new config.ManagedRule(this, 'RuleS3PublicRead', {
        configRuleName: ruleNames.s3Read,
        identifier: config.ManagedRuleIdentifiers.S3_BUCKET_PUBLIC_READ_PROHIBITED,
        description: 'だれでも読めるバケットを見つける',
        ruleScope,
      }),
      new config.ManagedRule(this, 'RuleIamUserNoPolicies', {
        configRuleName: ruleNames.iamUser,
        identifier: config.ManagedRuleIdentifiers.IAM_USER_NO_POLICIES_CHECK,
        description: 'ポリシーが直接付いている IAM ユーザーを見つける（グループかロールで付けるのが原則）',
        ruleScope,
      }),
    ];
    if (configReady) rules.forEach((r) => r.node.addDependency(configReady!));

    // ------------------------------------------------------------
    // ⑧ GuardDuty：脅威の検知（enableGuardDuty）
    // ------------------------------------------------------------
    let detector: guardduty.CfnDetector | undefined;
    if (props.enableGuardDuty) {
      const off = (name: string) => ({ name, status: 'DISABLED' });
      detector = new guardduty.CfnDetector(this, 'Detector', {
        enable: true,
        findingPublishingFrequency: 'FIFTEEN_MINUTES', // 同じ検出の「更新」を送る間隔（新しい検出はすぐ送られる）
        // ★ 追加の保護プラン（有料）は使わない。基本の検知（CloudTrail・VPC フローログ・DNS）だけにする
        features: [
          off('S3_DATA_EVENTS'),
          off('EKS_AUDIT_LOGS'),
          off('EBS_MALWARE_PROTECTION'),
          off('RDS_LOGIN_EVENTS'),
          off('LAMBDA_NETWORK_LOGS'),
          off('RUNTIME_MONITORING'),
        ],
      });
    }

    // ------------------------------------------------------------
    // ⑨ Security Hub CSPM：検出結果の集約（enableSecurityHub）
    // ------------------------------------------------------------
    if (props.enableSecurityHub) {
      new securityhub.CfnHub(this, 'Hub', {
        enableDefaultStandards: false, // ★ 標準（たくさんのチェック）は自動では有効にしない（費用を抑える）
        controlFindingGenerator: 'SECURITY_CONTROL',
        autoEnableControls: false,
      });
    }

    // ------------------------------------------------------------
    // ⑩ Lambda の共通部分と、通知用の Lambda（notify）
    // ------------------------------------------------------------
    const commonEnv: Record<string, string> = {
      PROJECT: project,
      TABLE_NAME: auditTable.tableName,
      TOPIC_ARN: topic.topicArn,
      TAG_KEY: tagKey,
      TAG_VALUE: tagValue,
      DRY_RUN: props.dryRun ? 'true' : 'false',
      DRILL_SOURCE: drillSource,
    };
    const makeFn = (id: string, name: string, handler: string, description: string, env: Record<string, string> = {}) => {
      // ロググループは明示的に作る（保存 1 週間・スタック削除で消える）
      const logGroup = new logs.LogGroup(this, `${id}Logs`, {
        logGroupName: `/aws/lambda/${project}-${name}`,
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: RemovalPolicy.DESTROY,
      });
      const fn = new lambda.Function(this, id, {
        functionName: `${project}-${name}`,
        description,
        runtime: lambda.Runtime.PYTHON_3_12,
        architecture: lambda.Architecture.ARM_64,
        handler,
        // lambda/ フォルダをまとめて 1 つの zip にする（共通の部品 shared/ を全員で使う。Docker 不要）
        code: lambda.Code.fromAsset(lambdaDir, { exclude: ['**/__pycache__', '**/*.pyc'] }),
        timeout: Duration.seconds(30),
        memorySize: 256,
        environment: { ...commonEnv, ...env },
        logGroup,
      });
      auditTable.grantReadWriteData(fn);
      topic.grantPublish(fn);
      return fn;
    };

    const notifyFn = makeFn('NotifyFn', 'notify', 'notify.app.handler',
      '危険な操作・脅威の検出を深刻度で振り分け、記録して通知する',
      { NOTIFY_MIN_SEVERITY: 'MEDIUM' });

    // ------------------------------------------------------------
    // ⑪ 自動修復の Lambda（remediate）：権限も「教材のタグ付き」「練習用バケット」に絞る
    // ------------------------------------------------------------
    const remediateFn = makeFn('RemediateFn', 'remediate', 'remediate.app.handler',
      'Config の違反を受け取り、教材のリソースだけを自動で直す',
      { RULE_SSH: ruleNames.ssh, RULE_S3_BPA: ruleNames.s3Bpa });
    remediateFn.addToRolePolicy(new iam.PolicyStatement({
      sid: 'Read',
      actions: ['ec2:DescribeSecurityGroups', 'ec2:DescribeSecurityGroupRules', 's3:GetBucketTagging',
        's3:GetBucketPublicAccessBlock', 'iam:ListUserTags'],
      resources: ['*'],
    }));
    remediateFn.addToRolePolicy(new iam.PolicyStatement({
      sid: 'RevokeOnlyTaggedSecurityGroups',
      actions: ['ec2:RevokeSecurityGroupIngress'],
      resources: [`arn:${Aws.PARTITION}:ec2:${Aws.REGION}:${Aws.ACCOUNT_ID}:security-group/*`],
      // ★ IAM でも安全装置：教材のタグが付いた SG にしか効かない
      conditions: { StringEquals: { [`aws:ResourceTag/${tagKey}`]: tagValue } },
    }));
    remediateFn.addToRolePolicy(new iam.PolicyStatement({
      sid: 'FixOnlyPracticeBucket',
      actions: ['s3:PutBucketPublicAccessBlock'],
      resources: [practiceBucket.bucketArn], // ★ 練習用のバケットだけ
    }));

    // ------------------------------------------------------------
    // ⑫ 承認付き修復の Lambda（対象の確認・承認の依頼・承認ページ・隔離・結果の記録）
    // ------------------------------------------------------------
    const checkTargetFn = makeFn('CheckTargetFn', 'check-target', 'incident.check_target.handler',
      '検出結果の対象が、教材のダミー EC2 かどうかを確かめる');
    checkTargetFn.addToRolePolicy(new iam.PolicyStatement({ actions: ['ec2:DescribeInstances'], resources: ['*'] }));

    // 承認ページ（Lambda 関数 URL）。メールのリンクから開く
    const approvalPageFn = makeFn('ApprovalPageFn', 'approval-page', 'incident.approval_page.handler',
      '承認・却下のページを表示し、Step Functions に結果を返す');
    approvalPageFn.addToRolePolicy(new iam.PolicyStatement({
      // タスクトークンの API は、リソースを絞れない（"*" を指定する）
      actions: ['states:SendTaskSuccess', 'states:SendTaskFailure'],
      resources: ['*'],
    }));
    const approvalUrl = approvalPageFn.addFunctionUrl({
      authType: lambda.FunctionUrlAuthType.NONE, // ★ 学習用の簡略化（07 章の WARNING）
    });

    const requestApprovalFn = makeFn('RequestApprovalFn', 'request-approval', 'incident.request_approval.handler',
      '承認のリンクをメールで送り、人の判断を待つ',
      { APPROVAL_URL: approvalUrl.url, APPROVAL_TIMEOUT_MINUTES: String(props.approvalTimeoutMinutes) });

    const isolateFn = makeFn('IsolateFn', 'isolate', 'incident.isolate.handler',
      'EC2 のセキュリティグループを隔離用に付け替える',
      { QUARANTINE_SG_ID: quarantineSg.securityGroupId });
    isolateFn.addToRolePolicy(new iam.PolicyStatement({ actions: ['ec2:DescribeInstances'], resources: ['*'] }));
    isolateFn.addToRolePolicy(new iam.PolicyStatement({
      sid: 'IsolateOnlyTaggedInstances',
      actions: ['ec2:ModifyInstanceAttribute', 'ec2:CreateTags'],
      resources: [
        `arn:${Aws.PARTITION}:ec2:${Aws.REGION}:${Aws.ACCOUNT_ID}:instance/*`,
        `arn:${Aws.PARTITION}:ec2:${Aws.REGION}:${Aws.ACCOUNT_ID}:security-group/*`,
      ],
      conditions: { StringEquals: { [`aws:ResourceTag/${tagKey}`]: tagValue } },
    }));

    const recordOutcomeFn = makeFn('RecordOutcomeFn', 'record-outcome', 'incident.record_outcome.handler',
      '承認フローの結果を監査ログに記録し、メールで知らせる');

    // ------------------------------------------------------------
    // ⑬ Step Functions：人の承認を待ってから隔離する
    // ------------------------------------------------------------
    const done = new sfn.Succeed(this, 'Done');
    const recordOutcome = new tasks.LambdaInvoke(this, 'RecordOutcome', {
      lambdaFunction: recordOutcomeFn,
      payloadResponseOnly: true,
      resultPath: sfn.JsonPath.DISCARD,
    }).next(done);
    const outcome = (id: string, action: string) => new sfn.Pass(this, id, {
      result: sfn.Result.fromObject({ action }),
      resultPath: '$.outcome',
    }).next(recordOutcome);

    const checkTarget = new tasks.LambdaInvoke(this, 'CheckTarget', {
      lambdaFunction: checkTargetFn,
      payloadResponseOnly: true, // 戻り値（対象の情報）が、次の状態の入力になる
    });

    const requestApproval = new tasks.LambdaInvoke(this, 'RequestApproval', {
      lambdaFunction: requestApprovalFn,
      integrationPattern: sfn.IntegrationPattern.WAIT_FOR_TASK_TOKEN, // ★ タスクトークンが返ってくるまで待つ
      payload: sfn.TaskInput.fromObject({
        taskToken: sfn.JsonPath.taskToken,
        target: sfn.JsonPath.entirePayload,
      }),
      resultPath: '$.decision',
      taskTimeout: sfn.Timeout.duration(Duration.minutes(props.approvalTimeoutMinutes)),
    });
    requestApproval.addCatch(outcome('Timeout', 'TIMEOUT'), { errors: ['States.Timeout'], resultPath: '$.error' });
    requestApproval.addCatch(outcome('ApprovalError', 'FAILED'), { errors: ['States.ALL'], resultPath: '$.error' });

    const isolate = new tasks.LambdaInvoke(this, 'Isolate', {
      lambdaFunction: isolateFn,
      payloadResponseOnly: true,
      resultPath: '$.isolation',
    });
    isolate.addCatch(outcome('IsolateFailed', 'FAILED'), { errors: ['States.ALL'], resultPath: '$.error' });
    isolate.next(outcome('Isolated', 'ISOLATED'));

    const definition = checkTarget.next(
      new sfn.Choice(this, 'IsOwnedTarget?')
        .when(sfn.Condition.booleanEquals('$.owned', true), requestApproval.next(
          new sfn.Choice(this, 'Approved?')
            .when(sfn.Condition.booleanEquals('$.decision.approved', true), isolate)
            .otherwise(outcome('Rejected', 'REJECTED')),
        ))
        .otherwise(outcome('NotOwned', 'NOT_OWNED')),
    );

    const sfnLogs = new logs.LogGroup(this, 'StateMachineLogs', {
      logGroupName: `/aws/vendedlogs/states/${project}-incident`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const stateMachine = new sfn.StateMachine(this, 'IncidentFlow', {
      stateMachineName: `${project}-incident`,
      stateMachineType: sfn.StateMachineType.STANDARD, // タスクトークンで待つには STANDARD
      definitionBody: sfn.DefinitionBody.fromChainable(definition),
      timeout: Duration.hours(2),
      logs: { destination: sfnLogs, level: sfn.LogLevel.ALL, includeExecutionData: true },
    });

    // ------------------------------------------------------------
    // ⑭ EventBridge のルール：検知したイベントを、種類と深刻度で振り分ける
    // ------------------------------------------------------------
    const lambdaTarget = (fn: lambda.IFunction) => new targets.LambdaFunction(fn, {
      retryAttempts: 2,
      maxEventAge: Duration.hours(1),
    });

    // (a) Config：教材のルールで「違反（NON_COMPLIANT）」になった → 自動修復
    new events.Rule(this, 'ConfigNonCompliantRule', {
      ruleName: `${project}-config-noncompliant`,
      description: 'Config の違反 → 自動修復の Lambda',
      eventPattern: {
        source: ['aws.config'],
        detailType: ['Config Rules Compliance Change'],
        detail: {
          messageType: ['ComplianceChangeNotification'],
          configRuleName: Object.values(ruleNames),
          newEvaluationResult: { complianceType: ['NON_COMPLIANT'] },
        },
      },
      targets: [lambdaTarget(remediateFn)],
    });

    // (b) CloudTrail：危険な操作（監視を止める・外に開く・鍵を作る） → 記録と通知
    new events.Rule(this, 'DangerousApiRule', {
      ruleName: `${project}-dangerous-api`,
      description: '危険な API の呼び出し → 通知の Lambda',
      eventPattern: {
        source: ['aws.ec2', 'aws.s3', 'aws.cloudtrail', 'aws.config', 'aws.guardduty', 'aws.securityhub', 'aws.iam', drillSource],
        detailType: ['AWS API Call via CloudTrail'],
        detail: {
          eventName: [
            // 外に開く
            'AuthorizeSecurityGroupIngress', 'DeleteBucketPublicAccessBlock', 'PutBucketPolicy', 'PutBucketAcl',
            // 監視・記録を止める
            'StopLogging', 'DeleteTrail', 'UpdateTrail', 'PutEventSelectors',
            'StopConfigurationRecorder', 'DeleteConfigurationRecorder', 'DeleteDeliveryChannel',
            'DeleteDetector', 'UpdateDetector', 'DisableSecurityHub',
            // 鍵・権限（us-east-1 から転送されてくる）
            'CreateAccessKey', 'CreateLoginProfile', 'PutUserPolicy', 'AttachUserPolicy', 'CreateUser',
          ],
        },
      },
      targets: [lambdaTarget(notifyFn)],
    });

    // (c) ルートユーザーのサインイン（us-east-1 から転送されてくる）
    new events.Rule(this, 'RootSignInRule', {
      ruleName: `${project}-root-signin`,
      description: 'ルートユーザーのサインイン → 通知の Lambda',
      eventPattern: {
        source: ['aws.signin', drillSource],
        detailType: ['AWS Console Sign In via CloudTrail'],
        detail: { userIdentity: { type: ['Root'] } },
      },
      targets: [lambdaTarget(notifyFn)],
    });

    // (d) GuardDuty：深刻度「高」（7 以上）で EC2 が対象 → 人の承認付きの隔離フロー
    const findingSources = ['aws.guardduty', drillSource];
    new events.Rule(this, 'HighInstanceFindingRule', {
      ruleName: `${project}-finding-high-instance`,
      description: 'GuardDuty 高（EC2）→ 承認付き修復の Step Functions',
      eventPattern: {
        source: findingSources,
        detailType: ['GuardDuty Finding'],
        detail: {
          severity: events.Match.greaterThanOrEqual(7),
          resource: { resourceType: ['Instance'] },
        },
      },
      targets: [new targets.SfnStateMachine(stateMachine, { retryAttempts: 2 })],
    });

    // (e) GuardDuty：中以上（4 以上）で EC2 以外が対象 → 記録と通知
    new events.Rule(this, 'OtherFindingRule', {
      ruleName: `${project}-finding-other`,
      description: 'GuardDuty 中・高（EC2 以外）→ 通知の Lambda',
      eventPattern: {
        source: findingSources,
        detailType: ['GuardDuty Finding'],
        detail: {
          severity: events.Match.greaterThanOrEqual(4),
          resource: { resourceType: events.Match.anythingBut('Instance') },
        },
      },
      targets: [lambdaTarget(notifyFn)],
    });

    // (f) GuardDuty：中（4 以上 7 未満）で EC2 が対象 → 記録と通知（隔離はしない）
    new events.Rule(this, 'MediumInstanceFindingRule', {
      ruleName: `${project}-finding-medium-instance`,
      description: 'GuardDuty 中（EC2）→ 通知の Lambda',
      eventPattern: {
        source: findingSources,
        detailType: ['GuardDuty Finding'],
        detail: {
          severity: events.Match.allOf(events.Match.greaterThanOrEqual(4), events.Match.lessThan(7)),
          resource: { resourceType: ['Instance'] },
        },
      },
      targets: [lambdaTarget(notifyFn)],
    });
    // 深刻度「低」（4 未満）はルールに当てはまらない → コンソールでまとめて見る（通知しない）

    // ------------------------------------------------------------
    // ⑮ 出力（tools/ のスクリプトが読む）
    // ------------------------------------------------------------
    const out = (key: string, value: string) => new CfnOutput(this, key, { value });
    out('AlertTopicArn', topic.topicArn);
    out('AuditTableName', auditTable.tableName);
    out('PracticeSecurityGroupId', practiceSg.securityGroupId);
    out('PracticeBucketName', practiceBucket.bucketName);
    out('PracticeUserName', practiceUser.userName);
    out('QuarantineSecurityGroupId', quarantineSg.securityGroupId);
    out('DummyInstanceId', dummyInstance ? dummyInstance.instanceId : 'none');
    out('StateMachineArn', stateMachine.stateMachineArn);
    out('ApprovalPageUrl', approvalUrl.url);
    out('RemediateFunctionName', remediateFn.functionName);
    out('ConfigRuleNames', Object.values(ruleNames).join(','));
    out('DrillEventSource', drillSource);
    out('DryRun', props.dryRun ? 'true' : 'false');
    // preflight.py が「このスタックが有効にしたもの」を見分けるための印
    out('ManagedGuardDuty', props.enableGuardDuty ? 'true' : 'false');
    out('ManagedConfigRecorder', props.enableConfigRecorder ? 'true' : 'false');
    out('ManagedSecurityHub', props.enableSecurityHub ? 'true' : 'false');
    out('DetectorId', detector ? detector.attrId : 'none');
  }
}
