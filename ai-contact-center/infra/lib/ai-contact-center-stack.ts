import * as path from 'path';
import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as cloudfront from 'aws-cdk-lib/aws-cloudfront';
import * as origins from 'aws-cdk-lib/aws-cloudfront-origins';
import * as connect from 'aws-cdk-lib/aws-connect';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as firehose from 'aws-cdk-lib/aws-kinesisfirehose';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as s3deploy from 'aws-cdk-lib/aws-s3-deployment';
import { ReservationBot } from './bot';
import { agentWhisperFlow, inboundFlow } from './flows';

export interface AiContactCenterStackProps extends StackProps {
  /** Connect のインスタンスのエイリアス（世界で 1 つだけ。管理画面の URL になる） */
  readonly instanceAlias: string;
  /** 架空の店の名前（あいさつ・営業時間の案内で使う） */
  readonly shopName: string;
  /** Polly の日本語の声（Kazuha・Tomoko・Takumi はニューラル対応） */
  readonly voiceId: string;
  /** オペレーターの受付時間（HH:MM） */
  readonly operatorOpen: string;
  readonly operatorClose: string;
  /** オペレーターが休みの曜日（例: ["MONDAY"]） */
  readonly operatorClosedDays: string[];
  /** 録音・チャットの記録・分析結果・問い合わせレコードを S3 に残す日数 */
  readonly retentionDays: number;
}

const DAYS = ['MONDAY', 'TUESDAY', 'WEDNESDAY', 'THURSDAY', 'FRIDAY', 'SATURDAY', 'SUNDAY'];
const DAY_JA: Record<string, string> = {
  MONDAY: '月', TUESDAY: '火', WEDNESDAY: '水', THURSDAY: '木', FRIDAY: '金', SATURDAY: '土', SUNDAY: '日',
};

function hhmm(value: string): { hours: number; minutes: number } {
  const m = /^(\d{1,2}):(\d{2})$/.exec(value.trim());
  if (!m || Number(m[1]) > 23 || Number(m[2]) > 59) throw new Error(`時刻「${value}」は HH:MM の形で書いてください（例: 09:00）`);
  return { hours: Number(m[1]), minutes: Number(m[2]) };
}

export class AiContactCenterStack extends Stack {
  constructor(scope: Construct, id: string, props: AiContactCenterStackProps) {
    super(scope, id, props);

    const project = 'ai-contact-center';
    const lambdaDir = path.join(__dirname, '..', '..', 'lambda');

    // Lambda ごとに保存期間 1 週間のロググループを作り、cdk destroy で消す
    const logGroupFor = (name: string) =>
      new logs.LogGroup(this, `${name}Logs`, {
        logGroupName: `/aws/lambda/${project}-${name}`,
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: RemovalPolicy.DESTROY,
      });

    // ------------------------------------------------------------
    // ① S3 バケット: 通話の録音・チャットの記録・Contact Lens の分析結果・問い合わせレコード（CTR）
    // ------------------------------------------------------------
    const bucket = new s3.Bucket(this, 'ContactDataBucket', {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL, // 録音は個人情報。公開しない
      enforceSSL: true,
      encryption: s3.BucketEncryption.S3_MANAGED, // 本番では KMS の鍵も検討（07 章）
      lifecycleRules: [
        // ★ 学習用に短くしている。本番の録音は、社内規程や法令で決めた期間だけ残す
        { id: 'expire-all', expiration: Duration.days(props.retentionDays) },
        { id: 'abort-multipart', abortIncompleteMultipartUploadAfter: Duration.days(1) },
      ],
      removalPolicy: RemovalPolicy.DESTROY,
      autoDeleteObjects: true, // 学習用: cdk destroy で中身ごと消す
    });

    // ------------------------------------------------------------
    // ② DynamoDB: 架空の予約データ（tools/seed_data.py で入れる）と「店からのお知らせ」
    // ------------------------------------------------------------
    const table = new dynamodb.TableV2(this, 'ReservationsTable', {
      tableName: `${project}-reservations`,
      partitionKey: { name: 'pk', type: dynamodb.AttributeType.STRING }, // RES#1001 / NOTICE
      billing: dynamodb.Billing.onDemand(),
      removalPolicy: RemovalPolicy.DESTROY, // 学習用: cdk destroy でデータごと消す
    });

    // ------------------------------------------------------------
    // ③ Lambda 2 つ: Lex のコードフック（予約の照会・変更）と、フローから呼ぶお知らせ
    // ------------------------------------------------------------
    const days = DAYS.filter((d) => !props.operatorClosedDays.map((x) => x.toUpperCase()).includes(d));
    const closedText = props.operatorClosedDays.length
      ? `（${props.operatorClosedDays.map((d) => DAY_JA[d.toUpperCase()] ?? d).join('・')}曜日はお休み）`
      : '';
    const operatorHoursText = `${props.operatorOpen}から${props.operatorClose}まで${closedText}`;

    const fnDefaults = {
      runtime: lambda.Runtime.PYTHON_3_12,
      architecture: lambda.Architecture.ARM_64,
      handler: 'app.handler',
      timeout: Duration.seconds(5), // Connect は最大 8 秒しか待たない。短く保つ
      memorySize: 256,
    };
    const codeOf = (name: string) =>
      lambda.Code.fromAsset(path.join(lambdaDir, name), { exclude: ['**/__pycache__/**'] });

    const botHookFn = new lambda.Function(this, 'BotHookFn', {
      ...fnDefaults,
      functionName: `${project}-bot-hook`,
      code: codeOf('bot_hook'),
      environment: {
        TABLE_NAME: table.tableName,
        SHOP_NAME: props.shopName,
        OPERATOR_HOURS: operatorHoursText,
        MAX_PARTY_SIZE: '8',
      },
      logGroup: logGroupFor('bot-hook'),
    });
    table.grantReadWriteData(botHookFn);

    const noticeFn = new lambda.Function(this, 'NoticeFn', {
      ...fnDefaults,
      functionName: `${project}-notice`,
      code: codeOf('notice'),
      environment: { TABLE_NAME: table.tableName, SHOP_NAME: props.shopName },
      logGroup: logGroupFor('notice'),
    });
    table.grantReadData(noticeFn);

    // ------------------------------------------------------------
    // ④ Amazon Connect のインスタンス（ユーザーは Connect の中で管理する）
    // ------------------------------------------------------------
    // フローのログの置き場所を先に作っておく（Connect が自動で作ると、保存期間なし・削除されないため）
    const flowLogs = new logs.LogGroup(this, 'FlowLogs', {
      logGroupName: `/aws/connect/${props.instanceAlias}`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const instance = new connect.CfnInstance(this, 'Instance', {
      instanceAlias: props.instanceAlias,
      identityManagementType: 'CONNECT_MANAGED', // ID とパスワードを Connect の中で管理する
      attributes: {
        inboundCalls: true, // 着信（電話番号・ウェブ通話）を受ける
        outboundCalls: false, // 発信はしない（電話番号がないため）
        contactflowLogs: true, // ★ フローのログを CloudWatch Logs に出す
        contactLens: true, // ★ Contact Lens（会話の分析）を使う
        autoResolveBestVoices: true,
      },
    });
    instance.node.addDependency(flowLogs);

    // ------------------------------------------------------------
    // ⑤ データの保存先: 録音・チャットの記録は S3、問い合わせレコード（CTR）は Firehose 経由で S3
    // ------------------------------------------------------------
    const prefix = `connect/${props.instanceAlias}`;
    new connect.CfnInstanceStorageConfig(this, 'CallRecordingsStorage', {
      instanceArn: instance.attrArn,
      resourceType: 'CALL_RECORDINGS',
      storageType: 'S3',
      s3Config: { bucketName: bucket.bucketName, bucketPrefix: `${prefix}/CallRecordings` },
    });
    new connect.CfnInstanceStorageConfig(this, 'ChatTranscriptsStorage', {
      instanceArn: instance.attrArn,
      resourceType: 'CHAT_TRANSCRIPTS',
      storageType: 'S3',
      s3Config: { bucketName: bucket.bucketName, bucketPrefix: `${prefix}/ChatTranscripts` },
    });
    const ctrStream = new firehose.DeliveryStream(this, 'CtrStream', {
      deliveryStreamName: `${project}-ctr`,
      destination: new firehose.S3Bucket(bucket, {
        dataOutputPrefix: 'ctr/!{timestamp:yyyy/MM/dd}/',
        errorOutputPrefix: 'ctr-errors/!{firehose:error-output-type}/!{timestamp:yyyy/MM/dd}/',
        bufferingInterval: Duration.seconds(60), // 1 分ごとにまとめて S3 に書く
      }),
    });
    new connect.CfnInstanceStorageConfig(this, 'CtrStorage', {
      instanceArn: instance.attrArn,
      resourceType: 'CONTACT_TRACE_RECORDS',
      storageType: 'KINESIS_FIREHOSE',
      kinesisFirehoseConfig: { firehoseArn: ctrStream.deliveryStreamArn },
    });

    // ------------------------------------------------------------
    // ⑥〜⑦ Lex V2 のボット（lib/bot.ts）と、Connect への関連付け
    // ------------------------------------------------------------
    const bot = new ReservationBot(this, 'ReservationBot', { project, hookFn: botHookFn, voiceId: props.voiceId });

    // Connect の問い合わせフローから、このボットのエイリアスと Lambda を使えるようにする
    const lexAssociation = new connect.CfnIntegrationAssociation(this, 'LexAssociation', {
      instanceId: instance.attrArn,
      integrationType: 'LEX_BOT',
      integrationArn: bot.aliasArn,
    });
    const lambdaAssociation = new connect.CfnIntegrationAssociation(this, 'NoticeLambdaAssociation', {
      instanceId: instance.attrArn,
      integrationType: 'LAMBDA_FUNCTION',
      integrationArn: noticeFn.functionArn,
    });
    noticeFn.addPermission('InvokeFromConnect', {
      principal: new iam.ServicePrincipal('connect.amazonaws.com'),
      action: 'lambda:InvokeFunction',
      sourceArn: instance.attrArn,
      sourceAccount: this.account,
    });

    // ------------------------------------------------------------
    // ⑧ オペレーターの受付時間・キュー・ルーティングプロファイル
    // ------------------------------------------------------------
    const hours = new connect.CfnHoursOfOperation(this, 'OperatorHours', {
      instanceArn: instance.attrArn,
      name: 'ほしまめ亭 オペレーター受付時間',
      description: `オペレーターの受付時間 ${operatorHoursText}`,
      timeZone: 'Asia/Tokyo',
      config: days.map((day) => ({ day, startTime: hhmm(props.operatorOpen), endTime: hhmm(props.operatorClose) })),
    });
    const queue = new connect.CfnQueue(this, 'ReservationQueue', {
      instanceArn: instance.attrArn,
      name: 'ほしまめ亭 予約窓口',
      description: '予約の確認・変更・キャンセルの相談',
      hoursOfOperationArn: hours.attrHoursOfOperationArn,
      maxContacts: 10, // 待てる問い合わせの上限（超えると QueueAtCapacity）
    });
    const routingProfile = new connect.CfnRoutingProfile(this, 'AgentRoutingProfile', {
      instanceArn: instance.attrArn,
      name: 'ほしまめ亭 オペレーター',
      description: '予約窓口のキューから、電話 1 件・チャット 2 件まで同時に受ける',
      defaultOutboundQueueArn: queue.attrQueueArn,
      mediaConcurrencies: [
        { channel: 'VOICE', concurrency: 1 },
        { channel: 'CHAT', concurrency: 2 },
      ],
      queueConfigs: [
        { priority: 1, delay: 0, queueReference: { channel: 'VOICE', queueArn: queue.attrQueueArn } },
        { priority: 1, delay: 0, queueReference: { channel: 'CHAT', queueArn: queue.attrQueueArn } },
      ],
    });

    // ------------------------------------------------------------
    // ⑨ 問い合わせフロー（lib/flows.ts）: ささやき → 着信のフロー
    // ------------------------------------------------------------
    const whisperFlow = new connect.CfnContactFlow(this, 'AgentWhisperFlow', {
      instanceArn: instance.attrArn,
      name: 'ほしまめ亭 オペレーターへのささやき',
      type: 'AGENT_WHISPER',
      description: '応答したオペレーターにだけ、用件と予約番号を伝える',
      content: this.toJsonString(agentWhisperFlow()),
    });
    const flow = new connect.CfnContactFlow(this, 'InboundFlow', {
      instanceArn: instance.attrArn,
      name: 'ほしまめ亭 予約受付',
      type: 'CONTACT_FLOW',
      description: 'あいさつ → Lex のボット → 必要なときだけオペレーター',
      content: this.toJsonString(
        inboundFlow({
          shopName: props.shopName,
          voiceId: props.voiceId,
          botAliasArn: bot.aliasArn,
          noticeFnArn: noticeFn.functionArn,
          hoursArn: hours.attrHoursOfOperationArn,
          queueArn: queue.attrQueueArn,
          whisperFlowArn: whisperFlow.attrContactFlowArn,
          operatorHoursText,
        }),
      ),
    });
    // フローを保存するときに、ボットと Lambda がインスタンスに関連付けられている必要がある
    flow.node.addDependency(lexAssociation, lambdaAssociation);

    // ------------------------------------------------------------
    // ⑩ お客様役のウェブページ（ブラウザ通話・チャットのウィジェットを置く）: S3 + CloudFront
    // ------------------------------------------------------------
    const siteBucket = new s3.Bucket(this, 'SiteBucket', {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL, // CloudFront からだけ読ませる（OAC）
      enforceSSL: true,
      encryption: s3.BucketEncryption.S3_MANAGED,
      removalPolicy: RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });
    const distribution = new cloudfront.Distribution(this, 'SiteDistribution', {
      comment: `${project} customer test page`,
      defaultRootObject: 'index.html',
      defaultBehavior: {
        origin: origins.S3BucketOrigin.withOriginAccessControl(siteBucket),
        viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS, // マイクを使うので HTTPS
        cachePolicy: cloudfront.CachePolicy.CACHING_DISABLED, // 学習用: 書き換えをすぐ反映する
      },
      priceClass: cloudfront.PriceClass.PRICE_CLASS_200,
    });
    new s3deploy.BucketDeployment(this, 'DeploySite', {
      sources: [s3deploy.Source.asset(path.join(__dirname, '..', '..', 'web'), { exclude: ['widget-snippet.html'] })],
      destinationBucket: siteBucket,
      prune: false, // ★ tools/publish_widget.py が置く widget.js を消さない
    });

    // ------------------------------------------------------------
    // ⑪ 出力（tools/ のスクリプトが CloudFormation から読む）
    // ------------------------------------------------------------
    const out = (name: string, value: string, description?: string) => new CfnOutput(this, name, { value, description });
    out('InstanceAlias', props.instanceAlias);
    out('InstanceId', instance.attrId);
    out('InstanceArn', instance.attrArn);
    out('AdminUrl', `https://${props.instanceAlias}.my.connect.aws/`, '管理画面（緊急アクセスかオペレーターでログイン）');
    out('CcpUrl', `https://${props.instanceAlias}.my.connect.aws/ccp-v2/`, 'オペレーターの画面（CCP）');
    out('InboundFlowArn', flow.attrContactFlowArn);
    out('QueueArn', queue.attrQueueArn);
    out('RoutingProfileArn', routingProfile.attrRoutingProfileArn);
    out('HoursOfOperationArn', hours.attrHoursOfOperationArn);
    out('BotId', bot.bot.attrId);
    out('BotAliasId', bot.alias.attrBotAliasId);
    out('TableName', table.tableName);
    out('DataBucketName', bucket.bucketName);
    out('SiteBucketName', siteBucket.bucketName);
    out('SiteUrl', `https://${distribution.distributionDomainName}`, 'お客様役のページ（ウィジェットのドメインに登録する）');
    out('DistributionId', distribution.distributionId);
    out('OperatorHoursText', operatorHoursText);
  }
}
