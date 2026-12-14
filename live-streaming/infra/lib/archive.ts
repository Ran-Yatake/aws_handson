import * as path from 'path';
import { Duration } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as events from 'aws-cdk-lib/aws-events';
import * as targets from 'aws-cdk-lib/aws-events-targets';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as mediaconvert from 'aws-cdk-lib/aws-mediaconvert';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as sns from 'aws-cdk-lib/aws-sns';
import * as subs from 'aws-cdk-lib/aws-sns-subscriptions';

export interface ArchiveAndNotifyProps {
  readonly project: string;
  readonly bucket: s3.IBucket;
  readonly table: dynamodb.ITableV2;
  readonly channelArn: string;
  readonly notifyEmail: string;
  readonly maxArchiveMinutes: number;
  readonly logGroupFor: (name: string) => logs.ILogGroup;
}

/** 配信開始の通知（⑨）・MediaConvert（⑩）・録画が終わったら MP4 にする流れ（⑪） */
export class ArchiveAndNotify extends Construct {
  public readonly topic: sns.Topic;
  public readonly jobTemplateName: string;

  constructor(scope: Construct, id: string, props: ArchiveAndNotifyProps) {
    super(scope, id);
    const { project, bucket, table } = props;

    // ------------------------------------------------------------
    // ⑨ 通知: 「配信が始まりました」を SNS でメールに送る（Lambda なし）
    // ------------------------------------------------------------
    this.topic = new sns.Topic(this, 'NotifyTopic', {
      topicName: `${project}-notify`,
      displayName: 'Hoshizora Live',
    });
    if (props.notifyEmail) {
      this.topic.addSubscription(new subs.EmailSubscription(props.notifyEmail));
    }
    const streamStartRule = new events.Rule(this, 'StreamStartRule', {
      ruleName: `${project}-stream-start`,
      description: 'Notify when the IVS channel goes live',
      eventPattern: {
        source: ['aws.ivs'],
        detailType: ['IVS Stream State Change'],
        resources: [props.channelArn], // このチャンネルのイベントだけ
        detail: { event_name: ['Stream Start'] },
      },
    });
    // 入力トランスフォーマー: イベントの JSON から値を取り出して、読みやすい文にしてから SNS に渡す
    streamStartRule.addTarget(
      new targets.SnsTopic(this.topic, {
        message: events.RuleTargetInput.fromText(
          `【ほしぞらライブ】配信が始まりました（${events.EventField.time}）。` +
            `視聴ページを開いてください。stream_id: ${events.EventField.fromPath('$.detail.stream_id')}`,
        ),
      }),
    );

    // ------------------------------------------------------------
    // ⑩ MediaConvert: ジョブが S3 を読み書きするためのロールと、出力の設定（ジョブテンプレート）
    // ------------------------------------------------------------
    const mediaConvertRole = new iam.Role(this, 'MediaConvertRole', {
      roleName: `${project}-mediaconvert`,
      assumedBy: new iam.ServicePrincipal('mediaconvert.amazonaws.com'),
      description: 'MediaConvert reads IVS recordings (ivs/) and writes MP4 archives (archives/)',
    });
    bucket.grantRead(mediaConvertRole, 'ivs/*');
    bucket.grantPut(mediaConvertRole, 'archives/*');

    this.jobTemplateName = `${project}-archive-mp4`;
    const jobTemplate = new mediaconvert.CfnJobTemplate(this, 'ArchiveJobTemplate', {
      name: this.jobTemplateName,
      description: 'IVS recording (HLS) -> MP4 (H.264 / AAC) for on-demand viewing',
      category: project,
      settingsJson: {
        TimecodeConfig: { Source: 'ZEROBASED' },
        Inputs: [
          {
            // 入力のファイル（FileInput）はジョブごとに Lambda が入れる
            TimecodeSource: 'ZEROBASED',
            VideoSelector: {},
            AudioSelectors: { 'Audio Selector 1': { DefaultSelection: 'DEFAULT' } },
          },
        ],
        OutputGroups: [
          {
            Name: 'File Group',
            OutputGroupSettings: {
              Type: 'FILE_GROUP_SETTINGS',
              // 出力先は Lambda が「archives/<セッション ID>/」に書き換える
              FileGroupSettings: { Destination: `s3://${bucket.bucketName}/archives/` },
            },
            Outputs: [
              {
                NameModifier: '_archive', // playlist.m3u8 → playlist_archive.mp4
                ContainerSettings: { Container: 'MP4', Mp4Settings: {} },
                VideoDescription: {
                  // 幅・高さを書かない = 入力と同じ大きさのまま（拡大しない）
                  CodecSettings: {
                    Codec: 'H_264',
                    H264Settings: {
                      RateControlMode: 'QVBR', // 画質を一定に保ちつつ、動きの少ない場面はビットレートを下げる
                      QvbrSettings: { QvbrQualityLevel: 7 },
                      MaxBitrate: 3000000,
                      SceneChangeDetect: 'TRANSITION_DETECTION',
                    },
                  },
                },
                AudioDescriptions: [
                  {
                    AudioSourceName: 'Audio Selector 1',
                    CodecSettings: {
                      Codec: 'AAC',
                      AacSettings: { Bitrate: 128000, CodingMode: 'CODING_MODE_2_0', SampleRate: 48000 },
                    },
                  },
                ],
              },
            ],
          },
        ],
      },
    });

    // ------------------------------------------------------------
    // ⑪ アーカイブの Lambda と、2 つの EventBridge のルール
    // ------------------------------------------------------------
    const archiveFn = new lambda.Function(this, 'ArchiveFn', {
      functionName: `${project}-archive`,
      runtime: lambda.Runtime.PYTHON_3_12,
      architecture: lambda.Architecture.ARM_64,
      handler: 'app.handler',
      code: lambda.Code.fromAsset(path.join(__dirname, '..', '..', 'lambda', 'archive')),
      timeout: Duration.seconds(30),
      memorySize: 256,
      environment: {
        TABLE_NAME: table.tableName,
        JOB_TEMPLATE_NAME: this.jobTemplateName,
        MEDIACONVERT_ROLE_ARN: mediaConvertRole.roleArn,
        TOPIC_ARN: this.topic.topicArn,
        PROJECT: project,
        MAX_ARCHIVE_MINUTES: String(props.maxArchiveMinutes),
      },
      logGroup: props.logGroupFor('archive'),
    });
    table.grantReadWriteData(archiveFn);
    bucket.grantRead(archiveFn, 'ivs/*'); // recording-ended.json を読む
    this.topic.grantPublish(archiveFn);
    archiveFn.addToRolePolicy(
      new iam.PolicyStatement({
        actions: ['mediaconvert:GetJobTemplate'],
        resources: [jobTemplate.attrArn],
      }),
    );
    archiveFn.addToRolePolicy(
      new iam.PolicyStatement({
        // CreateJob はキュー・テンプレート・プリセットなど複数のリソースにまたがるため * にしている
        actions: ['mediaconvert:CreateJob'],
        resources: ['*'],
      }),
    );
    // ★ MediaConvert に「このロールを使って」と渡す権限（PassRole）。渡す先を MediaConvert に限る
    archiveFn.addToRolePolicy(
      new iam.PolicyStatement({
        actions: ['iam:PassRole'],
        resources: [mediaConvertRole.roleArn],
        conditions: { StringEquals: { 'iam:PassedToService': 'mediaconvert.amazonaws.com' } },
      }),
    );

    // 録画が終わった（Recording End）→ MediaConvert のジョブを作る
    new events.Rule(this, 'RecordingEndRule', {
      ruleName: `${project}-recording-end`,
      description: 'Start a MediaConvert job when an IVS recording ends',
      eventPattern: {
        source: ['aws.ivs'],
        detailType: ['IVS Recording State Change'],
        resources: [props.channelArn],
        detail: { recording_status: ['Recording End'] },
      },
      targets: [new targets.LambdaFunction(archiveFn, { retryAttempts: 2, maxEventAge: Duration.hours(2) })],
    });

    // MediaConvert のジョブが終わった（COMPLETE / ERROR）→ アーカイブの状態を更新する
    new events.Rule(this, 'JobStateRule', {
      ruleName: `${project}-mediaconvert-job`,
      description: 'Update the archive status when a MediaConvert job finishes',
      eventPattern: {
        source: ['aws.mediaconvert'],
        detailType: ['MediaConvert Job State Change'],
        // この教材が作ったジョブだけ（ジョブの UserMetadata に project を入れている）
        detail: { status: ['COMPLETE', 'ERROR'], userMetadata: { project: [project] } },
      },
      targets: [new targets.LambdaFunction(archiveFn, { retryAttempts: 2, maxEventAge: Duration.hours(2) })],
    });

  }
}
