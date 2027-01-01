import { CfnOutput, RemovalPolicy, Stack, StackProps, Tags } from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import { CfnCluster } from 'aws-cdk-lib/aws-eks';
import * as eks from 'aws-cdk-lib/aws-eks-v2';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as ssm from 'aws-cdk-lib/aws-ssm';
import { Construct } from 'constructs';

export interface ClusterStackProps extends StackProps {
  availabilityZones: string[];
}

const CLUSTER_NAME = 'eks-basics';

export class ClusterStack extends Stack {
  constructor(scope: Construct, id: string, props: ClusterStackProps) {
    super(scope, id, props);
    Tags.of(this).add('Project', 'eks-basics');

    // ① ネットワーク。ノードはプライベートサブネットに置き、外へは NAT ゲートウェイから出る
    const vpc = new ec2.Vpc(this, 'Vpc', {
      vpcName: 'eks-basics-vpc',
      ipAddresses: ec2.IpAddresses.cidr('10.20.0.0/16'),
      availabilityZones: props.availabilityZones,
      natGateways: 1, // 学習用に 1 つだけ（本番は AZ ごとに 1 つ）。★ 時間課金
      subnetConfiguration: [
        { name: 'public', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 }, // ALB と NAT
        { name: 'private', subnetType: ec2.SubnetType.PRIVATE_WITH_EGRESS, cidrMask: 20 }, // ノードと Pod
      ],
    });

    // ② ノード（EC2）用のロール。クラスターに参加することと、ECR からイメージを取ることだけができる
    const nodeRole = new iam.Role(this, 'NodeRole', {
      roleName: 'eks-basics-node-role',
      assumedBy: new iam.ServicePrincipal('ec2.amazonaws.com'),
      managedPolicies: [
        iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonEKSWorkerNodeMinimalPolicy'),
        iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonEC2ContainerRegistryPullOnly'),
      ],
    });

    // ③ クラスター（EKS Auto Mode）。★ 時間課金
    const cluster = new eks.Cluster(this, 'Cluster', {
      clusterName: CLUSTER_NAME,
      version: eks.KubernetesVersion.V1_37,
      vpc,
      vpcSubnets: [{ subnetType: ec2.SubnetType.PRIVATE_WITH_EGRESS }],
      defaultCapacityType: eks.DefaultCapacityType.AUTOMODE,
      compute: { nodePools: ['general-purpose'], nodeRole }, // 組み込みのノードプールを 1 つだけ使う
      endpointAccess: eks.EndpointAccess.PUBLIC_AND_PRIVATE,
      bootstrapClusterCreatorAdminPermissions: false, // ④ だれも自動では管理者にしない（03 章で自分を登録する）
      outputConfigCommand: false,
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ⑤ 標準サポートが終わったら、延長サポート（料金 6 倍）に入らず、自動で次の版へ上げる
    const cfnCluster = cluster.node.defaultChild as CfnCluster;
    cfnCluster.addPropertyOverride('UpgradePolicy.SupportType', 'STANDARD');

    // ⑥ 「本日のおすすめ」。アプリが Pod Identity の権限で読む（05 章）
    const today = new ssm.StringParameter(this, 'Today', {
      parameterName: '/eks-basics/today',
      stringValue: 'まめぞう大福（焼き印つき）',
    });

    // ⑦ アプリ用のロール。読めるのは ⑥ の 1 つだけ。使えるのは mamezo 名前空間の mamezo-web だけ
    const podRole = new iam.Role(this, 'PodRole', {
      roleName: 'eks-basics-pod-role',
      assumedBy: podIdentityPrincipal('mamezo', 'mamezo-web'),
      description: 'Read one SSM parameter from the mamezo-web Pods',
    });
    podRole.addToPrincipalPolicy(new iam.PolicyStatement({
      actions: ['ssm:GetParameter'],
      resources: [today.parameterArn],
    }));

    // ⑧ ログ送信用のロールと、保存期間 1 週間のロググループ（07 章の選択課題で使う）
    new iam.Role(this, 'LogRole', {
      roleName: 'eks-basics-log-role',
      assumedBy: podIdentityPrincipal('amazon-cloudwatch', 'cloudwatch-agent'),
      managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('CloudWatchAgentServerPolicy')],
      description: 'Send container logs from the CloudWatch Observability add-on',
    });
    for (const kind of ['application', 'dataplane', 'host']) {
      new logs.LogGroup(this, `LogGroup-${kind}`, {
        logGroupName: `/aws/containerinsights/${CLUSTER_NAME}/${kind}`,
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: RemovalPolicy.DESTROY,
      });
    }

    new CfnOutput(this, 'ClusterName', { value: cluster.clusterName });
    new CfnOutput(this, 'KubeconfigCommand', {
      value: `aws eks update-kubeconfig --region ${this.region} --name ${CLUSTER_NAME}`,
    });
    new CfnOutput(this, 'PodRoleArn', { value: podRole.roleArn });
  }
}

/** EKS Pod Identity だけが、決めた名前空間とサービスアカウントのために使える、という信頼ポリシー */
function podIdentityPrincipal(namespace: string, serviceAccount: string): iam.IPrincipal {
  return new iam.ServicePrincipal('pods.eks.amazonaws.com', {
    conditions: {
      StringEquals: {
        'aws:RequestTag/eks-cluster-name': CLUSTER_NAME,
        'aws:RequestTag/kubernetes-namespace': namespace,
        'aws:RequestTag/kubernetes-service-account': serviceAccount,
      },
    },
  }).withSessionTags(); // sts:AssumeRole に加えて sts:TagSession も許す
}
