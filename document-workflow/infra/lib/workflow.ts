import { Aws, Duration, RemovalPolicy } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as sfn from 'aws-cdk-lib/aws-stepfunctions';
import * as tasks from 'aws-cdk-lib/aws-stepfunctions-tasks';

export interface ClaimWorkflowProps {
  readonly project: string;
  readonly table: dynamodb.ITableV2;
  readonly ocrFn: lambda.IFunction;
  readonly extractFn: lambda.IFunction;
  readonly validateFn: lambda.IFunction;
  /** 送信元のメールアドレス（空ならメールを送らない） */
  readonly senderEmail: string;
  readonly reviewerEmail: string;
  /** 人の確認を待つ時間の上限（分） */
  readonly reviewTimeoutMinutes: number;
  /** メールに書く確認画面の URL */
  readonly reviewPageUrl: string;
}

/**
 * 経費精算のワークフロー（Step Functions の標準ワークフロー、JSONata で記述）
 * ⑥ 準備・二重起動の防止
 * ⑦ 2 つの方式で読み取る（Parallel: Textract と Bedrock）と、検証（ルール）
 * ⑧ 行き先を決め、人の確認を待つ（.waitForTaskToken）
 * ⑨ 承認 / 差し戻し・SES の通知・監査ログ・失敗したときの後始末
 */
export class ClaimWorkflow extends Construct {
  readonly stateMachine: sfn.StateMachine;

  constructor(scope: Construct, id: string, props: ClaimWorkflowProps) {
    super(scope, id);
    const { table } = props;
    const S = (v: string) => tasks.DynamoAttributeValue.fromString(v);

    // DynamoDB のキー（申請 1 件 = META の項目）
    const claimKey = { pk: S('{% "CLAIM#" & $claimId %}'), sk: S('META') };
    const now = S('{% $states.context.State.EnteredTime %}');

    // 監査ログを 1 行書く（追記だけ）。sk は「時刻 + 状態の名前」で、同じ実行の中で重ならない
    const audit = (stateId: string, action: string, detail: string) =>
      tasks.DynamoPutItem.jsonata(this, stateId, {
        comment: `監査ログ: ${action}`,
        table,
        item: {
          pk: S('{% "CLAIM#" & $claimId %}'),
          sk: S("{% 'AUDIT#' & $states.context.State.EnteredTime & '#' & $states.context.State.Name %}"),
          at: now,
          actor: S('workflow'),
          action: S(action),
          detail: S(detail),
        },
      });

    // ------------------------------------------------------------
    // 通知メール（SES の SDK 統合）。送れなくてもワークフローは止めず、監査ログに残して先へ進む
    // ------------------------------------------------------------
    const mail = (stateId: string, to: string, subject: string, body: string, next: sfn.IChainable): sfn.State => {
      if (!props.senderEmail) {
        const skip = sfn.Pass.jsonata(this, `${stateId}Skipped`, { comment: 'senderEmail が空なのでメールは送らない' });
        skip.next(next);
        return skip;
      }
      const send = tasks.CallAwsService.jsonata(this, stateId, {
        comment: 'SES（API v2）の SendEmail を直接呼ぶ（Lambda なし）',
        service: 'sesv2',
        action: 'sendEmail',
        iamAction: 'ses:SendEmail', // IAM のアクション名はサービス名「ses」
        iamResources: [`arn:aws:ses:${Aws.REGION}:${Aws.ACCOUNT_ID}:identity/*`],
        parameters: {
          FromEmailAddress: props.senderEmail,
          Destination: { ToAddresses: [to] },
          Content: {
            Simple: {
              Subject: { Data: subject, Charset: 'UTF-8' },
              Body: { Text: { Data: body, Charset: 'UTF-8' } },
            },
          },
        },
        assign: { mailTo: to, mailSubject: subject, mailMessageId: '{% $states.result.MessageId %}' },
      });
      // 一時的なエラー（送信の速さの上限など）だけをやり直す
      send.addRetry({ errors: ['SesV2.TooManyRequestsException'], interval: Duration.seconds(2), backoffRate: 2, maxAttempts: 3 });
      // 送れなかった（サンドボックスで宛先が未検証など）→ 監査ログに残して先へ進む
      const failedAudit = audit(
        `${stateId}Failed`,
        'NOTIFY_FAILED',
        "{% $string({'to': $mailTo, 'error': $mailError.Error, 'cause': $substring($exists($mailError.Cause) ? $mailError.Cause : '-', 0, 300)}) %}",
      );
      send.addCatch(failedAudit, { errors: ['States.ALL'], assign: { mailError: '{% $states.errorOutput %}', mailTo: to } });
      failedAudit.next(next);
      send.next(audit(`${stateId}Sent`, 'NOTIFIED', "{% $string({'to': $mailTo, 'subject': $mailSubject, 'messageId': $mailMessageId}) %}")).next(next);
      return send;
    };

    // ------------------------------------------------------------
    // ⑥ 準備・二重起動の防止（冪等性）
    // ------------------------------------------------------------
    const prepare = sfn.Pass.jsonata(this, 'Prepare', {
      comment: 'S3 のイベントから必要な値を取り出す',
      assign: {
        bucket: '{% $states.input.detail.bucket.name %}',
        key: '{% $states.input.detail.object.key %}',
        // uploads/<claimId>.pdf → <claimId>
        claimId: "{% $substringBefore($substringAfter($states.input.detail.object.key, 'uploads/'), '.') %}",
      },
    });

    // 「アップロード待ち」のときだけ「処理中」に変える。2 回目の起動は条件に合わないので先に進まない
    const claim = tasks.DynamoUpdateItem.jsonata(this, 'ClaimDocument', {
      comment: 'WAITING_UPLOAD → PROCESSING（1 回だけ成功する）',
      table,
      key: claimKey,
      updateExpression: 'SET #status = :processing, executionArn = :exec, startedAt = :now, updatedAt = :now REMOVE expiresAt',
      conditionExpression: '#status = :waiting',
      expressionAttributeNames: { '#status': 'status' },
      expressionAttributeValues: {
        ':processing': S('PROCESSING'),
        ':waiting': S('WAITING_UPLOAD'),
        ':exec': S('{% $states.context.Execution.Id %}'),
        ':now': now,
      },
      returnValues: tasks.DynamoReturnValues.ALL_NEW,
      assign: {
        applicant: '{% $states.result.Attributes.applicant.S %}',
        email: '{% $states.result.Attributes.email.S %}',
      },
    });
    const alreadyHandled = sfn.Succeed.jsonata(this, 'AlreadyHandled', {
      comment: '二重起動・API を通らないアップロードは無視する',
    });
    claim.addCatch(alreadyHandled, { errors: ['DynamoDB.ConditionalCheckFailedException'] });
    const auditStarted = audit('AuditStarted', 'PROCESSING_STARTED', "{% $string({'key': $key, 'execution': $states.context.Execution.Name}) %}");

    // ------------------------------------------------------------
    // ⑦ 2 つの方式で同時に読み取る（Parallel）。片方が失敗しても、もう片方の結果で続ける
    // ------------------------------------------------------------
    const docInput = sfn.TaskInput.fromObject({ bucket: '{% $bucket %}', key: '{% $key %}', claimId: '{% $claimId %}' });
    // 一時的なエラー（呼び出しすぎ）だけを、指数バックオフでやり直す
    const throttleRetry: sfn.RetryProps = {
      errors: ['Throttled', 'Lambda.ServiceException', 'Lambda.AWSLambdaException', 'Lambda.SdkClientException', 'Lambda.TooManyRequestsException'],
      interval: Duration.seconds(2),
      backoffRate: 2,
      maxAttempts: 5,
      maxDelay: Duration.seconds(30),
      jitterStrategy: sfn.JitterType.FULL,
    };
    // 失敗したら「failed: true」という結果にして、Parallel 全体は止めない
    const failedResult = { failed: true, error: '{% $states.errorOutput.Error %}' };

    const ocr = tasks.LambdaInvoke.jsonata(this, 'ReadWithTextract', {
      comment: '方式 A: Textract（AnalyzeDocument: TABLES + LAYOUT）',
      lambdaFunction: props.ocrFn,
      payload: docInput,
      outputs: '{% $states.result.Payload %}',
      retryOnServiceExceptions: false,
    });
    ocr.addRetry(throttleRetry);
    ocr.addCatch(sfn.Pass.jsonata(this, 'TextractUnavailable'), { errors: ['States.ALL'], outputs: failedResult });

    const llm = tasks.LambdaInvoke.jsonata(this, 'ReadWithBedrock', {
      comment: '方式 B: Bedrock（Claude に画像・PDF を渡して JSON にする）',
      lambdaFunction: props.extractFn,
      payload: docInput,
      outputs: '{% $states.result.Payload %}',
      retryOnServiceExceptions: false,
    });
    llm.addRetry(throttleRetry);
    llm.addCatch(sfn.Pass.jsonata(this, 'BedrockUnavailable'), { errors: ['States.ALL'], outputs: failedResult });

    const read = sfn.Parallel.jsonata(this, 'ReadDocument', {
      comment: '2 つの方式で同時に読み取り、両方終わるのを待つ',
      assign: { ocr: '{% $states.result[0] %}', llm: '{% $states.result[1] %}' },
    });
    read.branch(ocr).branch(llm);

    const validate = tasks.LambdaInvoke.jsonata(this, 'Validate', {
      comment: '結果をまとめ、規程のルールと二重提出をチェックする',
      lambdaFunction: props.validateFn,
      payload: sfn.TaskInput.fromObject({
        claimId: '{% $claimId %}',
        bucket: '{% $bucket %}',
        key: '{% $key %}',
        ocr: '{% $ocr %}',
        llm: '{% $llm %}',
      }),
      retryOnServiceExceptions: false,
      assign: {
        decision: '{% $states.result.Payload.decision %}',
        summary: '{% $states.result.Payload.summary %}',
        reasons: '{% $states.result.Payload.reasons %}',
      },
    });
    validate.addRetry({ ...throttleRetry, errors: throttleRetry.errors!.filter((e) => e !== 'Throttled') });

    // ------------------------------------------------------------
    // ⑨ 承認 / 差し戻し（⑧ より先に作っておく。⑧ から使うため）
    // ------------------------------------------------------------
    const approved = sfn.Succeed.jsonata(this, 'Approved');
    const returned = sfn.Succeed.jsonata(this, 'Returned', { comment: '差し戻しで終わる（処理としては成功）' });

    const approve = tasks.DynamoUpdateItem.jsonata(this, 'Approve', {
      comment: '状態を APPROVED（承認）にする',
      table,
      key: claimKey,
      updateExpression: 'SET #status = :approved, approvedBy = :by, approvedAt = :now, updatedAt = :now REMOVE reviewToken',
      expressionAttributeNames: { '#status': 'status' },
      expressionAttributeValues: { ':approved': S('APPROVED'), ':by': S('{% $approvedBy %}'), ':now': now },
    });
    approve
      .next(audit('AuditApproved', 'APPROVED', "{% $string({'by': $approvedBy}) %}"))
      .next(
        mail(
          'MailApplicantApproved',
          '{% $email %}',
          "{% '[まめ経費] 承認されました: ' & $summary %}",
          "{% $applicant & ' さん\\n\\n経費精算の申請が承認されました。\\n\\n申請 ID: ' & $claimId & '\\n内容: ' & $summary & '\\n承認: ' & $approvedBy & '\\n\\n翌月 25 日の給与と一緒に振り込まれます（経費精算手順書 M-01）。\\n\\n※ このメールは学習用の教材から送られています。' %}",
          approved,
        ),
      );

    const returnClaim = tasks.DynamoUpdateItem.jsonata(this, 'ReturnClaim', {
      comment: '状態を RETURNED（差し戻し）にする',
      table,
      key: claimKey,
      updateExpression: 'SET #status = :returned, returnReason = :reason, updatedAt = :now REMOVE reviewToken',
      expressionAttributeNames: { '#status': 'status' },
      expressionAttributeValues: { ':returned': S('RETURNED'), ':reason': S('{% $returnReason %}'), ':now': now },
    });
    returnClaim
      .next(audit('AuditReturned', 'RETURNED', "{% $string({'reason': $returnReason}) %}"))
      .next(
        mail(
          'MailApplicantReturned',
          '{% $email %}',
          "{% '[まめ経費] 差し戻し: ' & $summary %}",
          "{% $applicant & ' さん\\n\\n経費精算の申請が差し戻されました。内容を確認して、もう一度申請してください。\\n\\n申請 ID: ' & $claimId & '\\n内容: ' & $summary & '\\n\\n理由:\\n' & $returnReason & '\\n\\n※ このメールは学習用の教材から送られています。' %}",
          returned,
        ),
      );

    const autoApprove = sfn.Pass.jsonata(this, 'AutoApprove', {
      comment: '問題なし → 自動で承認',
      assign: { approvedBy: 'auto (rules)' },
    });
    autoApprove.next(approve);
    const autoReturn = sfn.Pass.jsonata(this, 'AutoReturn', {
      comment: '規程上、精算できない → 自動で差し戻し',
      assign: { returnReason: '{% $reasons %}' },
    });
    autoReturn.next(returnClaim);

    // ------------------------------------------------------------
    // ⑧ 人の確認を待つ（コールバック）
    // ------------------------------------------------------------
    const requestReview = tasks.DynamoUpdateItem.jsonata(this, 'RequestReview', {
      comment: '状態を PENDING_REVIEW（確認待ち）にする',
      table,
      key: claimKey,
      updateExpression: 'SET #status = :pending, reviewReasons = :reasons, updatedAt = :now',
      expressionAttributeNames: { '#status': 'status' },
      expressionAttributeValues: { ':pending': S('PENDING_REVIEW'), ':reasons': S('{% $reasons %}'), ':now': now },
    });

    // ★ タスクトークンを DynamoDB に保存して「待つ」。確認画面の API が SendTaskSuccess を呼ぶまで、ここで止まる
    const waitForReview = tasks.CallAwsService.jsonata(this, 'WaitForReview', {
      comment: 'タスクトークンを保存し、確認者の承認 / 差し戻しを待つ',
      service: 'dynamodb',
      action: 'updateItem',
      integrationPattern: sfn.IntegrationPattern.WAIT_FOR_TASK_TOKEN,
      parameters: {
        TableName: table.tableName,
        Key: { pk: { S: '{% "CLAIM#" & $claimId %}' }, sk: { S: 'META' } },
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
      taskTimeout: sfn.Timeout.duration(Duration.minutes(props.reviewTimeoutMinutes)),
      // SendTaskSuccess の output（{"decision": "approve", "reviewer": ..., "comment": ...}）が結果になる
      assign: {
        reviewDecision: '{% $states.result.decision %}',
        reviewer: "{% $exists($states.result.reviewer) ? $states.result.reviewer : 'reviewer' %}",
        reviewComment: "{% $exists($states.result.comment) ? $states.result.comment : '' %}",
      },
    });
    const reviewTimedOut = sfn.Pass.jsonata(this, 'ReviewTimedOut', {
      comment: '確認されないまま時間切れ → 差し戻し（安全側に倒す）',
      assign: { returnReason: `- 確認の期限（${props.reviewTimeoutMinutes} 分）を過ぎました。もう一度申請してください。` },
    });
    reviewTimedOut.next(returnClaim);
    waitForReview.addCatch(reviewTimedOut, { errors: ['States.Timeout'] }); // ★ 先に書いた Catch から順に調べられる

    const humanApprove = sfn.Pass.jsonata(this, 'HumanApprove', { assign: { approvedBy: '{% $reviewer %}' } });
    humanApprove.next(approve);
    const humanReturn = sfn.Pass.jsonata(this, 'HumanReturn', {
      assign: { returnReason: "{% '- 確認者（' & $reviewer & '）: ' & $reviewComment %}" },
    });
    humanReturn.next(returnClaim);
    const reviewChoice = sfn.Choice.jsonata(this, 'ReviewDecision', { comment: '確認者の判断で分ける' })
      .when(sfn.Condition.jsonata("{% $reviewDecision = 'approve' %}"), humanApprove)
      .otherwise(humanReturn);

    requestReview
      .next(audit('AuditReviewRequested', 'REVIEW_REQUESTED', "{% $string({'reasons': $reasons}) %}"))
      .next(
        mail(
          'MailReviewer',
          props.reviewerEmail || 'unused@example.com',
          "{% '[まめ経費] 確認依頼: ' & $summary %}",
          `{% '経費精算の申請に、確認が必要な点があります。\\n\\n申請 ID: ' & $claimId & '\\n申請者: ' & $applicant & '\\n内容: ' & $summary & '\\n\\n確認が必要な理由:\\n' & $reasons & '\\n\\n確認画面: ${props.reviewPageUrl}#' & $claimId & '\\n${props.reviewTimeoutMinutes} 分以内に確認しないと、自動で差し戻されます。\\n\\n※ このメールは学習用の教材から送られています。' %}`,
          waitForReview,
        ),
      );
    waitForReview.next(reviewChoice);

    const decide = sfn.Choice.jsonata(this, 'Decide', { comment: '検証の結果で 3 つに分ける' })
      .when(sfn.Condition.jsonata("{% $decision = 'AUTO_RETURN' %}"), autoReturn, { comment: '規程上、精算できない' })
      .when(sfn.Condition.jsonata("{% $decision = 'REVIEW' %}"), requestReview, { comment: '人が確認する' })
      .otherwise(autoApprove);

    // ------------------------------------------------------------
    // ⑨ 失敗したときの後始末（Catch）
    // ------------------------------------------------------------
    const markFailed = tasks.DynamoUpdateItem.jsonata(this, 'MarkFailed', {
      comment: '状態を FAILED にし、エラーの名前と原因を残す',
      table,
      key: claimKey,
      updateExpression: 'SET #status = :failed, errorName = :err, errorCause = :cause, updatedAt = :now REMOVE reviewToken',
      expressionAttributeNames: { '#status': 'status' },
      expressionAttributeValues: {
        ':failed': S('FAILED'),
        ':err': S('{% $error.Error %}'),
        ':cause': S("{% $substring($exists($error.Cause) ? $error.Cause : '-', 0, 500) %}"),
        ':now': now,
      },
    });
    const failed = sfn.Fail.jsonata(this, 'Failed', {
      error: '{% $error.Error %}',
      cause: "{% $exists($error.Cause) ? $error.Cause : '-' %}",
    });
    markFailed.next(audit('AuditFailed', 'FAILED', "{% $string({'error': $error.Error}) %}")).next(failed);

    const catchAll = { errors: ['States.ALL'], assign: { error: '{% $states.errorOutput %}' } };
    for (const task of [claim, auditStarted, read, validate, requestReview, waitForReview, approve, returnClaim]) {
      task.addCatch(markFailed, catchAll);
    }

    // ------------------------------------------------------------
    // つなぐ
    // ------------------------------------------------------------
    const definition = prepare.next(claim).next(auditStarted).next(read).next(validate).next(decide);

    this.stateMachine = new sfn.StateMachine(this, 'StateMachine', {
      stateMachineName: `${props.project}-workflow`,
      stateMachineType: sfn.StateMachineType.STANDARD, // 人の確認を長く待つので「標準」
      queryLanguage: sfn.QueryLanguage.JSONATA,
      definitionBody: sfn.DefinitionBody.fromChainable(definition),
      timeout: Duration.minutes(props.reviewTimeoutMinutes + 30),
      comment: 'Expense claim: Textract + Bedrock extraction, policy checks, human review (callback), SES notification',
      removalPolicy: RemovalPolicy.DESTROY,
    });
  }
}
