import { RemovalPolicy, Stack } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as cloudwatch from 'aws-cdk-lib/aws-cloudwatch';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as fis from 'aws-cdk-lib/aws-fis';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as logs from 'aws-cdk-lib/aws-logs';

export interface ExperimentsProps {
  readonly namePrefix: string;
  readonly clusterName: string;
  /** サービスの名前（storefront・orders・inventory → ECS のサービス名） */
  readonly serviceNames: Record<'storefront' | 'orders' | 'inventory', string>;
  /** AZ 障害の実験で「止める」サブネット（タスクを置いているサブネットのうち、1 つ目の AZ のもの） */
  readonly azSubnet: ec2.ISubnet;
  /** 停止条件（このアラームが ALARM になったら、実験を途中で止める） */
  readonly guardAlarm: cloudwatch.IAlarm;
}

/**
 * ⑬ AWS FIS の実験テンプレート（05・07 章）
 *
 * どの実験にも、必ず停止条件（guardAlarm）を付ける。
 * 対象は「この教材のクラスターの、このサービスのタスク」だけに限る（ブラスト半径を小さくする）。
 */
export class Experiments extends Construct {
  /** 実験の名前 → テンプレート ID */
  readonly templateIds: Record<string, string> = {};
  readonly logGroup: logs.LogGroup;

  constructor(scope: Construct, id: string, props: ExperimentsProps) {
    super(scope, id);
    const p = props.namePrefix;
    const stack = Stack.of(this);

    // 実験のログ（いつ・何に・何をしたか）を残す。ポストモーテムで使う
    this.logGroup = new logs.LogGroup(this, 'Logs', {
      logGroupName: `/aws/fis/${p}`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // FIS が実験のときに使うロール（必要な操作だけを許可する）
    const role = new iam.Role(this, 'Role', {
      roleName: `${p}-fis-experiment`,
      assumedBy: new iam.ServicePrincipal('fis.amazonaws.com'),
      description: 'Role that AWS FIS uses to run chaos-drill experiments',
    });
    role.addToPolicy(new iam.PolicyStatement({
      sid: 'EcsTasks',
      actions: ['ecs:DescribeTasks', 'ecs:ListTasks', 'ecs:StopTask', 'ecs:DescribeContainerInstances', 'tag:GetResources'],
      resources: ['*'],
    }));
    role.addToPolicy(new iam.PolicyStatement({
      sid: 'SsmForTaskActions',
      actions: ['ssm:SendCommand', 'ssm:ListCommands', 'ssm:CancelCommand', 'ec2:DescribeInstances', 'ec2:DescribeSubnets'],
      resources: ['*'],
    }));
    role.addToPolicy(new iam.PolicyStatement({
      sid: 'NetworkDisrupt',
      actions: [
        'ec2:CreateNetworkAcl', 'ec2:CreateNetworkAclEntry', 'ec2:DeleteNetworkAcl', 'ec2:CreateTags',
        'ec2:DescribeNetworkAcls', 'ec2:DescribeVpcs', 'ec2:ReplaceNetworkAclAssociation',
        'ec2:DescribeManagedPrefixLists', 'ec2:GetManagedPrefixListEntries',
      ],
      resources: ['*'],
    }));
    role.addToPolicy(new iam.PolicyStatement({
      sid: 'Logs',
      actions: ['logs:CreateLogDelivery', 'logs:PutResourcePolicy', 'logs:DescribeResourcePolicies', 'logs:DescribeLogGroups'],
      resources: ['*'],
    }));

    const common = (name: string, description: string) => ({
      description,
      roleArn: role.roleArn,
      // ★ 停止条件: 安全装置のアラームが鳴ったら、実験を止めて元に戻す
      stopConditions: [{ source: 'aws:cloudwatch:alarm', value: props.guardAlarm.alarmArn }],
      logConfiguration: {
        logSchemaVersion: 2,
        cloudWatchLogsConfiguration: { LogGroupArn: `${this.logGroup.logGroupArn}` },
      },
      // 対象が 1 つも見つからなければ、実験を始めない（「何も起きなかった」の勘違いを防ぐ）
      experimentOptions: { emptyTargetResolutionMode: 'fail' },
      tags: { Name: `${p}-${name}` },
    });

    // ECS のタスクを対象にする（クラスターとサービスで絞る = ブラスト半径を限る）
    const tasksOf = (svc: keyof ExperimentsProps['serviceNames'], selectionMode: string) => ({
      resourceType: 'aws:ecs:task',
      selectionMode,
      parameters: { cluster: props.clusterName, service: props.serviceNames[svc] },
    });

    // ⑬-a CPU に負荷をかける（storefront のすべてのタスク・5 分）
    const cpu = new fis.CfnExperimentTemplate(this, 'Cpu', {
      ...common('cpu-stress', 'CPU stress on all storefront tasks for 5 minutes'),
      targets: { storefrontTasks: tasksOf('storefront', 'ALL') },
      actions: {
        cpuStress: {
          actionId: 'aws:ecs:task-cpu-stress',
          description: 'storefront のタスクの CPU を 100% 近くまで使う',
          parameters: { duration: 'PT5M', percent: '100' },
          targets: { Tasks: 'storefrontTasks' },
        },
      },
    });

    // ⑬-b 依存先（DynamoDB）への通信を遅くする（inventory のすべてのタスク・5 分・800 ミリ秒）
    const latency = new fis.CfnExperimentTemplate(this, 'Latency', {
      ...common('db-latency', 'Add 800 ms latency from inventory tasks to DynamoDB for 5 minutes'),
      targets: { inventoryTasks: tasksOf('inventory', 'ALL') },
      actions: {
        dbLatency: {
          actionId: 'aws:ecs:task-network-latency',
          description: 'inventory → DynamoDB の通信に 800 ミリ秒の遅れを入れる',
          parameters: {
            duration: 'PT5M',
            delayMilliseconds: '800',
            jitterMilliseconds: '100',
            sources: 'DYNAMODB', // DynamoDB のリージョンのエンドポイントへの通信だけ
            useEcsFaultInjectionEndpoints: 'true', // Fargate では必須
          },
          targets: { Tasks: 'inventoryTasks' },
        },
      },
    });

    // ⑬-c タスクを 1 つ止める（orders のタスクのうち 1 つ）
    const stopTask = new fis.CfnExperimentTemplate(this, 'StopTask', {
      ...common('stop-task', 'Stop one orders task'),
      targets: { ordersTask: tasksOf('orders', 'COUNT(1)') },
      actions: {
        stopTask: {
          actionId: 'aws:ecs:stop-task',
          description: 'orders のタスクを 1 つ止める（ECS が新しいタスクを起動し直すか）',
          targets: { Tasks: 'ordersTask' },
        },
      },
    });

    // ⑬-d AZ 障害のまね: 1 つ目の AZ の「タスクのサブネット」の通信を、すべて止める（5 分）
    const az = new fis.CfnExperimentTemplate(this, 'Az', {
      ...common('az-outage', `Cut all network traffic of the app subnet in ${props.azSubnet.availabilityZone} for 5 minutes`),
      targets: {
        azSubnet: {
          resourceType: 'aws:ec2:subnet',
          selectionMode: 'ALL',
          resourceArns: [stack.formatArn({ service: 'ec2', resource: 'subnet', resourceName: props.azSubnet.subnetId })],
        },
      },
      actions: {
        disrupt: {
          actionId: 'aws:network:disrupt-connectivity',
          description: '1 つ目の AZ のタスクのサブネットを、ネットワークから切り離す',
          parameters: { duration: 'PT5M', scope: 'all' },
          targets: { Subnets: 'azSubnet' },
        },
      },
    });

    this.templateIds = {
      cpu: cpu.attrId,
      latency: latency.attrId,
      'stop-task': stopTask.attrId,
      az: az.attrId,
    };
  }
}
