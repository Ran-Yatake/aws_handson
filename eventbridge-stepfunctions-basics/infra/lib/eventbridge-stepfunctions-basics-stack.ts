import * as fs from 'fs';
import * as path from 'path';
import { ArnFormat, CfnOutput, Duration, RemovalPolicy, Stack, StackProps, Tags, TimeZone } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as events from 'aws-cdk-lib/aws-events';
import * as targets from 'aws-cdk-lib/aws-events-targets';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as scheduler from 'aws-cdk-lib/aws-scheduler';
import * as schedulerTargets from 'aws-cdk-lib/aws-scheduler-targets';
import * as sns from 'aws-cdk-lib/aws-sns';
import * as subs from 'aws-cdk-lib/aws-sns-subscriptions';
import * as sfn from 'aws-cdk-lib/aws-stepfunctions';

export interface EventBridgeStepFunctionsBasicsStackProps extends StackProps {
  /** 承認依頼のメールを受け取るアドレス。空なら、メールの購読は作らない */
  readonly approverEmail: string;
  /** true なら、平日 9:00 の定期スケジュールを有効にする（既定は無効で作る） */
  readonly scheduleEnabled: boolean;
}

const ROOT = path.join(__dirname, '..', '..');

export class EventBridgeStepFunctionsBasicsStack extends Stack {
  constructor(scope: Construct, id: string, props: EventBridgeStepFunctionsBasicsStackProps) {
    super(scope, id, props);

    // ------------------------------------------------------------
    // ① 共通の設定：名前の先頭とタグ
    // ------------------------------------------------------------
    const project = 'eventbridge-stepfunctions-basics';
    Tags.of(this).add('Project', project);

    // ------------------------------------------------------------
    // ② 依頼を記録する DynamoDB テーブル
    // ------------------------------------------------------------
    const table = new dynamodb.TableV2(this, 'Requests', {
      tableName: `${project}-requests`,
      partitionKey: { name: 'request_id', type: dynamodb.AttributeType.STRING },
      sortKey: { name: 'record', type: dynamodb.AttributeType.STRING }, // REQUEST / ROOM#1 / SUPPLIES
      billing: dynamodb.Billing.onDemand(),
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ------------------------------------------------------------
    // ③ 作業の班を決める Lambda 関数
    // ------------------------------------------------------------
    const assignName = `${project}-assign-staff`;
    const assignLogs = new logs.LogGroup(this, 'AssignStaffLogs', {
      logGroupName: `/aws/lambda/${assignName}`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const assignStaff = new lambda.Function(this, 'AssignStaff', {
      functionName: assignName,
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'app.handler',
      code: lambda.Code.fromAsset(path.join(ROOT, 'lambda', 'assign_staff')),
      timeout: Duration.seconds(10),
      memorySize: 128,
      environment: { REPAIRED: 'false' },
      logGroup: assignLogs,
    });

    // ------------------------------------------------------------
    // ④ 承認依頼を送る SNS トピック（メールの購読は approverEmail を指定したときだけ）
    // ------------------------------------------------------------
    const approvalTopic = new sns.Topic(this, 'Approval', { topicName: `${project}-approval` });
    if (props.approverEmail) {
      approvalTopic.addSubscription(new subs.EmailSubscription(props.approverEmail));
    }

    // ------------------------------------------------------------
    // ⑤ カスタムイベントバス（ルールを使う classic のバス）
    // ------------------------------------------------------------
    const bus = new events.EventBus(this, 'Bus', { eventBusName: `${project}-bus` });

    // ------------------------------------------------------------
    // ⑥ ステートマシン（06 章の完成形の ASL を、そのまま使う）
    // ------------------------------------------------------------
    // ASL の中の「コンソール編の名前」を ${…} に置きかえ、CloudFormation に CDK 版の名前を入れてもらう
    const placeholders: Record<string, string> = {
      'komorebi-requests': '${RequestsTable}',
      'komorebi-assign-staff': '${AssignFunction}',
      'arn:aws:sns:ap-northeast-1:123456789012:komorebi-approval': '${ApprovalTopicArn}',
      'komorebi-bus': '${EventBusName}',
    };
    let definition = fs.readFileSync(path.join(ROOT, 'statemachine', '04-approval.asl.json'), 'utf8');
    for (const [name, placeholder] of Object.entries(placeholders)) {
      if (!definition.includes(name)) throw new Error(`ASL に ${name} が見つかりません`);
      definition = definition.split(name).join(placeholder);
    }
    const flow = new sfn.StateMachine(this, 'RequestFlow', {
      stateMachineName: `${project}-request-flow`,
      stateMachineType: sfn.StateMachineType.STANDARD, // 人の承認を待つので Standard
      definitionBody: sfn.DefinitionBody.fromString(definition),
      definitionSubstitutions: {
        RequestsTable: table.tableName,
        AssignFunction: assignStaff.functionName,
        ApprovalTopicArn: approvalTopic.topicArn,
        EventBusName: bus.eventBusName,
      },
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ------------------------------------------------------------
    // ⑦ ステートマシンの権限（ASL を文字列で渡したので、自分で付ける）
    // ------------------------------------------------------------
    table.grant(flow, 'dynamodb:PutItem', 'dynamodb:UpdateItem');
    assignStaff.grantInvoke(flow);
    approvalTopic.grantPublish(flow);
    bus.grantPutEventsTo(flow);

    // ------------------------------------------------------------
    // ⑧ ルール：依頼のイベント → ステートマシン、すべてのイベント → ログ
    // ------------------------------------------------------------
    new events.Rule(this, 'RequestReceivedRule', {
      ruleName: `${project}-request-received`,
      eventBus: bus,
      eventPattern: { source: ['komorebi.reception'], detailType: ['WorkRequested'] },
      targets: [new targets.SfnStateMachine(flow, { input: events.RuleTargetInput.fromEventPath('$.detail') })],
    });

    const eventLogs = new logs.LogGroup(this, 'EventLogs', {
      logGroupName: `/aws/events/${project}`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    // EventBridge がこのロググループに書いてよい、というリソースポリシー
    eventLogs.addToResourcePolicy(new iam.PolicyStatement({
      principals: [new iam.ServicePrincipal('events.amazonaws.com'), new iam.ServicePrincipal('delivery.logs.amazonaws.com')],
      actions: ['logs:CreateLogStream', 'logs:PutLogEvents'],
      resources: [eventLogs.logGroupArn],
    }));
    const logAllRule = new events.Rule(this, 'LogAllRule', {
      ruleName: `${project}-log-all`,
      eventBus: bus,
      eventPattern: { source: events.Match.prefix('komorebi.') },
    });
    // targets.CloudWatchLogGroup は権限を付けるための Lambda（カスタムリソース）を作るので、ここでは ARN だけを渡す
    logAllRule.addTarget({
      bind: () => ({
        arn: this.formatArn({ service: 'logs', resource: 'log-group', resourceName: eventLogs.logGroupName, arnFormat: ArnFormat.COLON_RESOURCE_NAME }),
      }),
    });

    // ------------------------------------------------------------
    // ⑨ スケジュール：平日 9:00（日本時間）に定期清掃の依頼を出す（既定は無効）
    // ------------------------------------------------------------
    const detail = JSON.parse(fs.readFileSync(path.join(ROOT, 'events', 'schedule-detail.json'), 'utf8'));
    new scheduler.Schedule(this, 'DailyRequest', {
      scheduleName: `${project}-weekday-0900`,
      description: 'Weekday 9:00 JST: publish a regular cleaning request',
      enabled: props.scheduleEnabled,
      schedule: scheduler.ScheduleExpression.cron({
        minute: '0', hour: '9', weekDay: 'MON-FRI', timeZone: TimeZone.ASIA_TOKYO,
      }),
      target: new schedulerTargets.EventBridgePutEvents({
        eventBus: bus,
        source: 'komorebi.reception',
        detailType: 'WorkRequested',
        detail: scheduler.ScheduleTargetInput.fromObject(detail),
      }),
    });

    // ------------------------------------------------------------
    // ⑩ 出力：動作確認に使う名前とコマンド
    // ------------------------------------------------------------
    new CfnOutput(this, 'StateMachineArn', { value: flow.stateMachineArn });
    new CfnOutput(this, 'SendRequestCommand', { value: `python send_requests.py --bus ${project}-bus --count 1 --large` });
    new CfnOutput(this, 'FlowStatusCommand', { value: `python flow_status.py --state-machine ${project}-request-flow` });
    new CfnOutput(this, 'ApproveCommand', { value: `python approve.py list --state-machine ${project}-request-flow` });
  }
}
