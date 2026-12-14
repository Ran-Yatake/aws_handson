import { Duration, RemovalPolicy } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as sns from 'aws-cdk-lib/aws-sns';
import * as sfn from 'aws-cdk-lib/aws-stepfunctions';
import * as tasks from 'aws-cdk-lib/aws-stepfunctions-tasks';

export interface ImageWorkflowProps {
  readonly project: string;
  readonly bucket: s3.IBucket;
  readonly table: dynamodb.ITableV2;
  readonly topic: sns.ITopic;
  readonly thumbnailFn: lambda.IFunction;
  /** 人の確認を待つ時間の上限（分） */
  readonly reviewTimeoutMinutes: number;
  /** 判定ルールの既定値（DynamoDB の CONFIG に値がないときに使う） */
  readonly defaultReviewThreshold: number;
  readonly defaultRejectThreshold: number;
  readonly defaultReviewLabels: string[];
}

/**
 * 画像処理のワークフロー（Step Functions の標準ワークフロー、JSONata で記述）
 * ⑥ 準備・二重起動の防止・ルールの読み込み
 * ⑦ 並列の解析（サムネイル・不適切画像の判定・自動タグ付け）と Retry
 * ⑧ 判定（Choice）と、人の確認を待つ（.waitForTaskToken）
 * ⑨ 失敗したときの後始末（Catch と補償処理）
 */
export class ImageWorkflow extends Construct {
  readonly stateMachine: sfn.StateMachine;

  constructor(scope: Construct, id: string, props: ImageWorkflowProps) {
    super(scope, id);
    const { bucket, table, topic, thumbnailFn } = props;

    // DynamoDB のキー（画像 1 枚 = 1 項目）
    const imageKey = {
      pk: tasks.DynamoAttributeValue.fromString('{% "IMG#" & $imageId %}'),
      sk: tasks.DynamoAttributeValue.fromString('META'),
    };
    // 状態に入った時刻（ISO 8601）
    const now = tasks.DynamoAttributeValue.fromString('{% $states.context.State.EnteredTime %}');

    // ------------------------------------------------------------
    // ⑥ 準備・二重起動の防止（冪等性）・判定ルールの読み込み
    // ------------------------------------------------------------
    // EventBridge のイベントから、バケット名・キー・画像 ID を取り出して「変数」に入れる
    const prepare = sfn.Pass.jsonata(this, 'Prepare', {
      comment: 'S3 のイベントから必要な値を取り出す',
      assign: {
        bucket: '{% $states.input.detail.bucket.name %}',
        key: '{% $states.input.detail.object.key %}',
        size: '{% $states.input.detail.object.size %}',
        // uploads/<imageId>.jpg → <imageId>
        imageId: "{% $substringBefore($substringAfter($states.input.detail.object.key, 'uploads/'), '.') %}",
      },
    });

    // 「アップロード待ち」のときだけ「処理中」に変える（条件付き書き込み）。
    // 同じ画像で 2 回起動されても、2 回目は条件に合わないので先に進まない
    const claim = tasks.DynamoUpdateItem.jsonata(this, 'ClaimImage', {
      comment: 'WAITING_UPLOAD → PROCESSING（1 回だけ成功する）',
      table,
      key: imageKey,
      updateExpression: 'SET #status = :processing, executionArn = :exec, startedAt = :now, updatedAt = :now REMOVE expiresAt',
      conditionExpression: '#status = :waiting',
      expressionAttributeNames: { '#status': 'status' },
      expressionAttributeValues: {
        ':processing': tasks.DynamoAttributeValue.fromString('PROCESSING'),
        ':waiting': tasks.DynamoAttributeValue.fromString('WAITING_UPLOAD'),
        ':exec': tasks.DynamoAttributeValue.fromString('{% $states.context.Execution.Id %}'),
        ':now': now,
      },
      returnValues: tasks.DynamoReturnValues.ALL_NEW,
      assign: {
        // 学習用の「わざと失敗させる」モード（API で投稿するときに指定できる）
        testMode: "{% $exists($states.result.Attributes.testMode.S) ? $states.result.Attributes.testMode.S : 'none' %}",
        title: '{% $states.result.Attributes.title.S %}',
        owner: '{% $states.result.Attributes.owner.S %}',
      },
    });
    claim.addRetry({ errors: ['DynamoDB.ProvisionedThroughputExceededException', 'DynamoDB.ThrottlingException'], interval: Duration.seconds(1), backoffRate: 2, maxAttempts: 3 });

    // すでに処理済み（または API を通らずに置かれたファイル）→ 何もせずに終わる
    const alreadyHandled = sfn.Succeed.jsonata(this, 'AlreadyHandled', {
      comment: '二重起動・API を通らないアップロードは無視する',
    });
    claim.addCatch(alreadyHandled, { errors: ['DynamoDB.ConditionalCheckFailedException'] });

    // 判定ルールを DynamoDB から読む（なければ cdk.json の既定値）。コードを変えずにルールを変えられる
    const reviewLabelsJson = JSON.stringify(props.defaultReviewLabels).replace(/"/g, "'");
    const loadRules = tasks.DynamoGetItem.jsonata(this, 'LoadRules', {
      comment: '判定ルール（しきい値・要確認ラベル）を読む',
      table,
      key: {
        pk: tasks.DynamoAttributeValue.fromString('CONFIG'),
        sk: tasks.DynamoAttributeValue.fromString('moderation'),
      },
      assign: {
        rules: `{% (
          $item := $states.result.Item;
          {
            'reviewThreshold': $item.reviewThreshold.N ? $number($item.reviewThreshold.N) : ${props.defaultReviewThreshold},
            'rejectThreshold': $item.rejectThreshold.N ? $number($item.rejectThreshold.N) : ${props.defaultRejectThreshold},
            'reviewLabels': $item.reviewLabels.SS ? [$item.reviewLabels.SS] : ${reviewLabelsJson}
          }
        ) %}`,
      },
    });

    // ------------------------------------------------------------
    // ⑦ 並列の解析（Parallel）: サムネイル（Lambda）と、Rekognition 2 種（SDK 統合）
    // ------------------------------------------------------------
    // A. サムネイルを作る（Lambda。Pillow をレイヤーで使う）
    const makeThumbnail = tasks.LambdaInvoke.jsonata(this, 'MakeThumbnail', {
      comment: 'Pillow でサムネイルを作り、thumbnails/ に置く',
      lambdaFunction: thumbnailFn,
      payload: sfn.TaskInput.fromObject({
        bucket: '{% $bucket %}',
        key: '{% $key %}',
        imageId: '{% $imageId %}',
        testMode: '{% $testMode %}',
        // 何回目の再試行か（flaky モードで「最初の 2 回だけ失敗」に使う）
        retryCount: '{% $states.context.State.RetryCount %}',
      }),
      outputs: '{% $states.result.Payload %}',
      retryOnServiceExceptions: false, // Retry は下で自分で書く（何を何回やり直すかを見えるようにする）
    });
    // 一時的なエラーだけを、指数バックオフ（2 秒 → 4 秒 → 8 秒、ゆらぎ付き）でやり直す
    makeThumbnail.addRetry({
      errors: ['TransientError', 'Lambda.ServiceException', 'Lambda.AWSLambdaException', 'Lambda.SdkClientException', 'Lambda.TooManyRequestsException'],
      interval: Duration.seconds(2),
      backoffRate: 2,
      maxAttempts: 3,
      maxDelay: Duration.seconds(30),
      jitterStrategy: sfn.JitterType.FULL,
    });
    // InvalidImage・ImageTooLarge・SimulatedCrash は、やり直しても直らないので Retry しない

    const s3Image = { S3Object: { Bucket: '{% $bucket %}', Name: '{% $key %}' } };
    const readUploads = new iam.PolicyStatement({
      actions: ['s3:GetObject'],
      resources: [bucket.arnForObjects('uploads/*')], // Rekognition は、呼び出した側（ステートマシン）の権限で S3 を読む
    });
    const rekognitionRetry: sfn.RetryProps = {
      errors: ['Rekognition.ThrottlingException', 'Rekognition.ProvisionedThroughputExceededException', 'Rekognition.InternalServerErrorException'],
      interval: Duration.seconds(2),
      backoffRate: 2,
      maxAttempts: 4,
      jitterStrategy: sfn.JitterType.FULL,
    };

    // B. 不適切な画像の判定（Lambda を使わず、Step Functions から Rekognition の API を直接呼ぶ）
    const detectModeration = tasks.CallAwsService.jsonata(this, 'DetectModerationLabels', {
      comment: 'Rekognition で不適切なコンテンツのラベルと確信度を調べる',
      service: 'rekognition',
      action: 'detectModerationLabels',
      parameters: { Image: s3Image, MinConfidence: 40 },
      iamResources: ['*'],
      additionalIamStatements: [readUploads],
      outputs: `{% {
        'labels': [$states.result.ModerationLabels.{ 'name': Name, 'parent': ParentName, 'confidence': $round(Confidence, 1) }],
        'max': $round($max([0, $states.result.ModerationLabels.Confidence]), 1)
      } %}`,
    });
    detectModeration.addRetry(rekognitionRetry);

    // C. 自動タグ付け（写っているものの名前）
    const detectLabels = tasks.CallAwsService.jsonata(this, 'DetectLabels', {
      comment: 'Rekognition で写っているもの（ラベル）を調べる',
      service: 'rekognition',
      action: 'detectLabels',
      parameters: { Image: s3Image, MaxLabels: 10, MinConfidence: 70 },
      iamResources: ['*'],
      additionalIamStatements: [readUploads],
      outputs: '{% [$states.result.Labels.Name] %}',
    });
    detectLabels.addRetry(rekognitionRetry);

    const analyze = sfn.Parallel.jsonata(this, 'Analyze', {
      comment: '3 つの処理を同時に行い、全部終わるのを待つ',
      // 結果は枝の順番どおりの配列になる: [サムネイル, 判定, ラベル]
      assign: {
        thumb: '{% $states.result[0] %}',
        moderation: '{% $states.result[1] %}',
        labels: '{% $states.result[2] %}',
      },
    });
    analyze.branch(makeThumbnail).branch(detectModeration).branch(detectLabels);

    // ルールに当てはまるラベル（例: Text = 文字が写っている）を取り出す
    const evaluate = sfn.Pass.jsonata(this, 'Evaluate', {
      comment: '要確認ラベルに当てはまるものを数える',
      assign: {
        reviewHits: '{% [$labels[$ in $rules.reviewLabels]] %}',
      },
    });

    // ------------------------------------------------------------
    // ⑧ 判定（Choice）と、人の確認を待つ（コールバック）
    // ------------------------------------------------------------
    const publishedMessage = `{% $string({
      'type': 'PUBLISHED',
      'imageId': $imageId,
      'title': $title,
      'owner': $owner,
      'thumbKey': $thumb.thumbKey,
      'labels': $labels,
      'publishedAt': $states.context.State.EnteredTime
    }) %}`;

    // 公開する（DynamoDB を SDK 統合で直接更新）→ SNS に「公開した」を流す
    const publish = tasks.DynamoUpdateItem.jsonata(this, 'Publish', {
      comment: '状態を PUBLISHED にする',
      table,
      key: imageKey,
      updateExpression: 'SET #status = :published, publishedAt = :now, updatedAt = :now, thumbKey = :thumb, labelsJson = :labels, moderationJson = :mod REMOVE reviewToken',
      expressionAttributeNames: { '#status': 'status' },
      expressionAttributeValues: {
        ':published': tasks.DynamoAttributeValue.fromString('PUBLISHED'),
        ':now': now,
        ':thumb': tasks.DynamoAttributeValue.fromString('{% $thumb.thumbKey %}'),
        ':labels': tasks.DynamoAttributeValue.fromString('{% $string($labels) %}'),
        ':mod': tasks.DynamoAttributeValue.fromString('{% $string($moderation) %}'),
      },
    });
    const notifyPublished = tasks.SnsPublish.jsonata(this, 'NotifyPublished', {
      comment: '「公開した」を SNS に流す（SQS → 新着フィードの Lambda へ）',
      topic,
      message: sfn.TaskInput.fromText(publishedMessage),
      messageAttributes: { type: { value: 'PUBLISHED' } }, // サブスクリプションのフィルターに使う
    });
    const published = sfn.Succeed.jsonata(this, 'Published');

    // 非公開にする（自動の却下・人の却下・確認のタイムアウト）
    const reject = tasks.DynamoUpdateItem.jsonata(this, 'Reject', {
      comment: '状態を REJECTED（非公開）にする',
      table,
      key: imageKey,
      updateExpression: 'SET #status = :rejected, reason = :reason, updatedAt = :now, thumbKey = :thumb, labelsJson = :labels, moderationJson = :mod REMOVE reviewToken',
      expressionAttributeNames: { '#status': 'status' },
      expressionAttributeValues: {
        ':rejected': tasks.DynamoAttributeValue.fromString('REJECTED'),
        ':reason': tasks.DynamoAttributeValue.fromString('{% $rejectReason %}'),
        ':now': now,
        ':thumb': tasks.DynamoAttributeValue.fromString('{% $thumb.thumbKey %}'),
        ':labels': tasks.DynamoAttributeValue.fromString('{% $string($labels) %}'),
        ':mod': tasks.DynamoAttributeValue.fromString('{% $string($moderation) %}'),
      },
    });
    const rejected = sfn.Succeed.jsonata(this, 'Rejected', { comment: '非公開で終わる（処理としては成功）' });

    // 自動の却下（確信度がとても高い）
    const autoReject = sfn.Pass.jsonata(this, 'AutoReject', {
      assign: { rejectReason: "{% 'auto: moderation ' & $string($moderation.max) & ' >= ' & $string($rules.rejectThreshold) %}" },
    });

    // 人の確認を頼む: 状態を PENDING_REVIEW にし、管理者にメールで知らせる
    const requestReview = tasks.DynamoUpdateItem.jsonata(this, 'RequestReview', {
      comment: '状態を PENDING_REVIEW（確認待ち）にする',
      table,
      key: imageKey,
      updateExpression: 'SET #status = :pending, reason = :reason, updatedAt = :now, thumbKey = :thumb, labelsJson = :labels, moderationJson = :mod',
      expressionAttributeNames: { '#status': 'status' },
      expressionAttributeValues: {
        ':pending': tasks.DynamoAttributeValue.fromString('PENDING_REVIEW'),
        ':reason': tasks.DynamoAttributeValue.fromString(
          "{% 'moderation max=' & $string($moderation.max) & ', hits=' & $join($reviewHits, ',') %}",
        ),
        ':now': now,
        ':thumb': tasks.DynamoAttributeValue.fromString('{% $thumb.thumbKey %}'),
        ':labels': tasks.DynamoAttributeValue.fromString('{% $string($labels) %}'),
        ':mod': tasks.DynamoAttributeValue.fromString('{% $string($moderation) %}'),
      },
    });
    const notifyAdmin = tasks.SnsPublish.jsonata(this, 'NotifyAdmin', {
      comment: '管理者にメールで知らせる（SNS のメールのサブスクリプション）',
      topic,
      subject: `[${props.project}] 確認待ちの画像があります`,
      message: sfn.TaskInput.fromText(
        "{% '確認待ちの画像があります。\\n\\n画像 ID: ' & $imageId & '\\nタイトル: ' & $title & '\\n投稿者: ' & $owner & '\\nラベル: ' & $join($labels, ', ') & '\\n要確認の理由: ' & $join($reviewHits, ', ') & ' / moderation max=' & $string($moderation.max) & '\\n\\n確認するには: python review.py list' %}",
      ),
      messageAttributes: { type: { value: 'REVIEW_REQUESTED' } },
    });

    // ★ コールバック: タスクトークンを DynamoDB に保存して「待つ」。
    //   review.py（管理者）が SendTaskSuccess を呼ぶまで、この状態で止まる（標準ワークフローは最大 1 年待てる）
    const waitForReview = tasks.CallAwsService.jsonata(this, 'WaitForReview', {
      comment: 'タスクトークンを保存し、管理者の承認 / 却下を待つ',
      service: 'dynamodb',
      action: 'updateItem',
      integrationPattern: sfn.IntegrationPattern.WAIT_FOR_TASK_TOKEN,
      parameters: {
        TableName: table.tableName,
        Key: { pk: { S: '{% "IMG#" & $imageId %}' }, sk: { S: 'META' } },
        UpdateExpression: 'SET reviewToken = :token, reviewRequestedAt = :now',
        ConditionExpression: '#status = :pending',
        ExpressionAttributeNames: { '#status': 'status' },
        ExpressionAttributeValues: {
          ':token': { S: '{% $states.context.Task.Token %}' },
          ':now': { S: '{% $states.context.State.EnteredTime %}' },
          ':pending': { S: 'PENDING_REVIEW' },
        },
      },
      iamResources: [table.tableArn],
      iamAction: 'dynamodb:UpdateItem',
      // 待つ時間の上限。超えると States.Timeout というエラーになる
      taskTimeout: sfn.Timeout.duration(Duration.minutes(props.reviewTimeoutMinutes)),
      // SendTaskSuccess の output（{"decision": "approve", ...}）が、この状態の結果になる
      assign: {
        decision: '{% $states.result.decision %}',
        reviewer: "{% $exists($states.result.reviewer) ? $states.result.reviewer : 'admin' %}",
        comment: "{% $exists($states.result.comment) ? $states.result.comment : '' %}",
      },
    });

    // タイムアウトしたら「非公開」にする（安全側に倒す）
    const reviewTimedOut = sfn.Pass.jsonata(this, 'ReviewTimedOut', {
      comment: '確認されないまま時間切れ → 非公開',
      assign: { rejectReason: "{% 'review timeout (" + props.reviewTimeoutMinutes + " min)' %}" },
    });
    waitForReview.addCatch(reviewTimedOut, { errors: ['States.Timeout'] });

    const humanRejected = sfn.Pass.jsonata(this, 'HumanRejected', {
      assign: { rejectReason: "{% 'rejected by ' & $reviewer & ($comment != '' ? ': ' & $comment : '') %}" },
    });

    const reviewDecision = sfn.Choice.jsonata(this, 'ReviewDecision', { comment: '管理者の判断で分ける' })
      .when(sfn.Condition.jsonata("{% $decision = 'approve' %}"), publish)
      .otherwise(humanRejected);

    const decide = sfn.Choice.jsonata(this, 'Decide', { comment: '判定の結果で 3 つに分ける' })
      .when(sfn.Condition.jsonata('{% $moderation.max >= $rules.rejectThreshold %}'), autoReject, {
        comment: '確信度がとても高い → 自動で非公開',
      })
      .when(sfn.Condition.jsonata('{% $moderation.max >= $rules.reviewThreshold or $count($reviewHits) > 0 %}'), requestReview, {
        comment: '疑わしい・要確認ラベルがある → 人が確認',
      })
      .otherwise(publish);

    // ------------------------------------------------------------
    // ⑨ 失敗したときの後始末（Catch → 補償処理）
    // ------------------------------------------------------------
    // 途中で作ったサムネイルを消す（なければ何もしない = 何回実行しても同じ結果）
    const deleteThumbnail = tasks.CallAwsService.jsonata(this, 'DeleteThumbnail', {
      comment: '補償処理: 作りかけのサムネイルを消す',
      service: 's3',
      action: 'deleteObject',
      parameters: { Bucket: '{% $bucket %}', Key: "{% 'thumbnails/' & $imageId & '.jpg' %}" },
      iamResources: [bucket.arnForObjects('thumbnails/*')],
      iamAction: 's3:DeleteObject',
    });
    deleteThumbnail.addRetry({ errors: ['States.ALL'], interval: Duration.seconds(2), backoffRate: 2, maxAttempts: 3 });

    const markFailed = tasks.DynamoUpdateItem.jsonata(this, 'MarkFailed', {
      comment: '状態を FAILED にし、エラーの名前と原因を残す',
      table,
      key: imageKey,
      updateExpression: 'SET #status = :failed, errorName = :err, errorCause = :cause, updatedAt = :now REMOVE thumbKey, reviewToken',
      expressionAttributeNames: { '#status': 'status' },
      expressionAttributeValues: {
        ':failed': tasks.DynamoAttributeValue.fromString('FAILED'),
        ':err': tasks.DynamoAttributeValue.fromString('{% $error.Error %}'),
        ':cause': tasks.DynamoAttributeValue.fromString("{% $substring($exists($error.Cause) ? $error.Cause : '-', 0, 500) %}"),
        ':now': now,
      },
    });
    const notifyFailed = tasks.SnsPublish.jsonata(this, 'NotifyFailed', {
      comment: '管理者に失敗を知らせる',
      topic,
      subject: `[${props.project}] 画像の処理に失敗しました`,
      message: sfn.TaskInput.fromText("{% '画像の処理に失敗しました。\\n\\n画像 ID: ' & $imageId & '\\nエラー: ' & $error.Error %}"),
      messageAttributes: { type: { value: 'FAILED' } },
    });
    const failed = sfn.Fail.jsonata(this, 'Failed', {
      comment: '実行を「失敗」で終える（コンソールで赤く見える）',
      error: '{% $error.Error %}',
      cause: "{% $exists($error.Cause) ? $error.Cause : '-' %}",
    });
    deleteThumbnail.next(markFailed).next(notifyFailed).next(failed);

    // Catch で受けたエラー（Error と Cause）を変数 error に入れてから、補償処理へ
    // （Pass と Choice には Catch を付けられないので、Task と Parallel にだけ付ける）
    const catchAll = { errors: ['States.ALL'], assign: { error: '{% $states.errorOutput %}' } };
    for (const task of [loadRules, analyze, publish, notifyPublished, requestReview, notifyAdmin, waitForReview, reject]) {
      task.addCatch(deleteThumbnail, catchAll);
    }
    claim.addCatch(deleteThumbnail, catchAll); // 条件に合わない以外のエラー

    // ------------------------------------------------------------
    // つなぐ
    // ------------------------------------------------------------
    publish.next(notifyPublished).next(published);
    autoReject.next(reject);
    humanRejected.next(reject);
    reviewTimedOut.next(reject);
    reject.next(rejected);
    requestReview.next(notifyAdmin).next(waitForReview).next(reviewDecision);

    const definition = prepare.next(claim).next(loadRules).next(analyze).next(evaluate).next(decide);

    this.stateMachine = new sfn.StateMachine(this, 'StateMachine', {
      stateMachineName: `${props.project}-workflow`,
      stateMachineType: sfn.StateMachineType.STANDARD, // コールバックで長く待つので「標準」
      queryLanguage: sfn.QueryLanguage.JSONATA,
      definitionBody: sfn.DefinitionBody.fromChainable(definition),
      // 確認待ちの時間 + 30 分で、実行全体を打ち切る
      timeout: Duration.minutes(props.reviewTimeoutMinutes + 30),
      comment: 'Image pipeline: thumbnail + Rekognition + human review',
      removalPolicy: RemovalPolicy.DESTROY,
    });
  }
}
