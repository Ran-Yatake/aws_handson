import { CfnOutput, RemovalPolicy, Size, Stack, StackProps, Tags } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as efs from 'aws-cdk-lib/aws-efs';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as s3 from 'aws-cdk-lib/aws-s3';

export interface EfsSharedStorageStackProps extends StackProps {
  /** サーバーを置く 2 つの AZ（例: ["ap-northeast-1a", "ap-northeast-1c"]） */
  readonly availabilityZones: string[];
  /** インスタンスタイプ（例: t3.micro） */
  readonly instanceType: string;
  /** true なら、1 台目（AZ a）に EBS の追加ボリューム（gp3 1 GiB）を付けて /data にマウントする */
  readonly createEbsVolume: boolean;
  /** true なら、EFS のアクセスポイント（/desk・UID 1000）を作る */
  readonly createAccessPoint: boolean;
}

export class EfsSharedStorageStack extends Stack {
  constructor(scope: Construct, id: string, props: EfsSharedStorageStackProps) {
    super(scope, id, props);
    const [azA, azC] = props.availabilityZones;

    // ------------------------------------------------------------
    // ① 共通の設定：名前の先頭とタグ
    // ------------------------------------------------------------
    const project = 'efs-shared-storage';
    // このスタックが作るものすべてに Project=efs-shared-storage を付ける（後片付けの確認に使う）
    Tags.of(this).add('Project', project);

    // ------------------------------------------------------------
    // ② VPC：2 つの AZ にパブリックサブネット（NAT ゲートウェイなし）
    // ------------------------------------------------------------
    // コンソール編では「デフォルト VPC」の 1a・1c のサブネットを使った。CDK では同じ形の VPC を自分で作る。
    // EFS のマウント（fs-xxxx.efs.<region>.amazonaws.com の名前解決）には DNS の設定が必要（既定で有効）。
    const vpc = new ec2.Vpc(this, 'Vpc', {
      vpcName: `${project}-vpc`,
      ipAddresses: ec2.IpAddresses.cidr('10.0.0.0/16'),
      availabilityZones: props.availabilityZones, // AZ は名前で指定（fromLookup を使わない）
      natGateways: 0, // NAT ゲートウェイは時間課金なので作らない
      subnetConfiguration: [
        { name: 'public', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 }, // 10.0.0.0/24・10.0.1.0/24
      ],
      enableDnsHostnames: true,
      enableDnsSupport: true,
      restrictDefaultSecurityGroup: false, // 補助の Lambda を作らないため（このスタックでは既定の SG を使わない）
    });

    // ------------------------------------------------------------
    // ③ セキュリティグループ：EC2 用（インバウンドなし）と EFS 用（EC2 の SG からの 2049 番だけ）
    // ------------------------------------------------------------
    const ec2Sg = new ec2.SecurityGroup(this, 'Ec2Sg', {
      vpc,
      securityGroupName: `${project}-ec2-sg`,
      description: 'Editorial servers: no inbound (Session Manager only)',
      allowAllOutbound: true, // dnf・Session Manager・S3・EFS への通信に使う
    });
    // ★ インバウンドのルールは 1 つもない（SSH の 22 番も開けない）

    const efsSg = new ec2.SecurityGroup(this, 'EfsSg', {
      vpc,
      securityGroupName: `${project}-efs-sg`,
      description: 'EFS mount targets: NFS 2049 from editorial servers only',
      allowAllOutbound: false, // EFS 側から外へ出ていく通信は不要
    });
    // ソースに「IP アドレス」ではなく「EC2 の SG」を指定する（その SG が付いたものだけ許可）
    efsSg.addIngressRule(ec2Sg, ec2.Port.tcp(2049), 'NFS from editorial servers');

    // ------------------------------------------------------------
    // ④ EFS ファイルシステム：2 つの AZ にマウントターゲット。cdk destroy で消える
    // ------------------------------------------------------------
    const fileSystem = new efs.FileSystem(this, 'DraftsFs', {
      fileSystemName: `${project}-drafts`,
      vpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC }, // 各 AZ のサブネットにマウントターゲットを 1 つずつ
      securityGroup: efsSg,
      encrypted: true, // 保管時の暗号化（AWS 管理のキー）
      performanceMode: efs.PerformanceMode.GENERAL_PURPOSE, // 汎用（ほとんどの用途はこれ）
      throughputMode: efs.ThroughputMode.ELASTIC, // 使った分だけ自動で伸び縮み（推奨）
      lifecyclePolicy: efs.LifecyclePolicy.AFTER_30_DAYS, // 30 日読まれないファイルは IA（低頻度アクセス）へ
      outOfInfrequentAccessPolicy: efs.OutOfInfrequentAccessPolicy.AFTER_1_ACCESS, // 1 回読まれたら Standard に戻す
      enableAutomaticBackups: false, // 学習用：AWS Backup の復旧ポイントを残さない（本番では true を検討）
      allowAnonymousAccess: true, // コンソール編と同じく「ファイルシステムポリシーなし」（IAM 認可は 09 章の発展課題）
      removalPolicy: RemovalPolicy.DESTROY, // 学習用：cdk destroy で中身ごと消す（本番は RETAIN）
    });

    // ------------------------------------------------------------
    // ⑤ アクセスポイント（任意）：/desk ディレクトリに、決まったユーザー（UID 1000）として入る入口
    // ------------------------------------------------------------
    let accessPoint: efs.AccessPoint | undefined;
    if (props.createAccessPoint) {
      accessPoint = fileSystem.addAccessPoint('DeskAccessPoint', {
        path: '/desk',
        createAcl: { ownerUid: '1000', ownerGid: '1000', permissions: '755' }, // 無ければこの持ち主で作る
        posixUser: { uid: '1000', gid: '1000' }, // だれがマウントしても UID 1000 として扱う
      });
      Tags.of(accessPoint).add('Name', `${project}-desk-ap`);
    }

    // ------------------------------------------------------------
    // ⑥ S3 バケット：同じ下書きを「API でやり取りする置き場所」にも置いて比べる
    // ------------------------------------------------------------
    const bucket = new s3.Bucket(this, 'DraftsBucket', {
      // バケット名は世界で 1 つ。CDK に自動で付けさせる（出力で確認）
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL, // 公開しない
      encryption: s3.BucketEncryption.S3_MANAGED,
      enforceSSL: true, // HTTPS 以外のアクセスを拒否
      removalPolicy: RemovalPolicy.DESTROY, // 学習用：cdk destroy で消す
      autoDeleteObjects: true, // 学習用：中身があっても消せるように（CDK が補助の Lambda を作る）
    });

    // ------------------------------------------------------------
    // ⑦ IAM ロール：Session Manager ＋ この S3 バケットの読み書きだけ
    // ------------------------------------------------------------
    const role = new iam.Role(this, 'InstanceRole', {
      roleName: `${project}-ec2-role`,
      assumedBy: new iam.ServicePrincipal('ec2.amazonaws.com'),
      description: 'Session Manager + read/write the drafts bucket',
      managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonSSMManagedInstanceCore')],
    });
    bucket.grantReadWrite(role); // このバケットだけ（ほかのバケットは触れない）

    // ------------------------------------------------------------
    // ⑧ user data：efs-utils を入れ、/etc/fstab に書いて EFS を自動でマウントする
    // ------------------------------------------------------------
    const makeUserData = (withEbs: boolean): ec2.UserData => {
      const ud = ec2.UserData.forLinux();
      ud.addCommands(
        'set -euxo pipefail',
        'dnf install -y amazon-efs-utils',
        'mkdir -p /mnt/efs',
        // _netdev：ネットワークが使えるようになってからマウント／tls：転送中の暗号化
        `echo "${fileSystem.fileSystemId}:/ /mnt/efs efs _netdev,noresvport,tls 0 0" >> /etc/fstab`,
        // マウントターゲットの DNS が引けるまで、少し待ちながらくり返す
        'for i in $(seq 1 30); do mount -a -t efs && mountpoint -q /mnt/efs && break; sleep 10; done',
        'mkdir -p /mnt/efs/drafts',
        'chmod 1777 /mnt/efs/drafts', // 学習用：だれでも書ける（/tmp と同じ。他人のファイルは消せない）
      );
      if (withEbs) {
        ud.addCommands(
          // 追加の EBS（/dev/sdf で付けたもの）は、t3 などの Nitro では /dev/nvme1n1 のような名前になる
          // ルートのディスク以外で、最初に見つかったディスクを探す（アタッチが終わるまで待つ）
          'ROOT_DISK=$(lsblk -no PKNAME "$(findmnt -no SOURCE /)")',
          'DEV=""',
          'for i in $(seq 1 30); do DEV=$(lsblk -dpno NAME,TYPE | awk \'$2=="disk"{print $1}\' | grep -v "/dev/${ROOT_DISK}$" | head -n1 || true); [ -n "$DEV" ] && break; sleep 10; done',
          'if [ -n "$DEV" ]; then',
          '  blkid "$DEV" || mkfs -t xfs "$DEV"', // まだフォーマットされていなければ XFS でフォーマット
          '  mkdir -p /data',
          '  echo "UUID=$(blkid -s UUID -o value "$DEV") /data xfs defaults,nofail 0 2" >> /etc/fstab', // nofail：外れていても起動を止めない
          '  mount -a',
          '  chmod 1777 /data',
          'fi',
        );
      }
      return ud;
    };

    // ------------------------------------------------------------
    // ⑨ EC2 インスタンス × 2：別々の AZ に 1 台ずつ（取材班 = a、校閲班 = c）
    // ------------------------------------------------------------
    const makeInstance = (id: string, name: string, az: string, withEbs: boolean): ec2.Instance => {
      const instance = new ec2.Instance(this, id, {
        instanceName: `${project}-${name}`,
        vpc,
        vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC, availabilityZones: [az] }, // この AZ のサブネットに置く
        instanceType: new ec2.InstanceType(props.instanceType),
        // 最新の AL2023 の AMI ID は、デプロイのときに SSM パラメータから読む（synth に認証情報は不要）
        machineImage: ec2.MachineImage.latestAmazonLinux2023(),
        securityGroup: ec2Sg,
        role,
        userData: makeUserData(withEbs),
        userDataCausesReplacement: true, // user data を書き換えたら作り直す（初回の起動でしか動かないため）
        requireImdsv2: true,
        blockDevices: [
          {
            deviceName: '/dev/xvda', // AL2023 のルートボリューム
            volume: ec2.BlockDeviceVolume.ebs(8, {
              volumeType: ec2.EbsDeviceVolumeType.GP3,
              encrypted: true,
              deleteOnTermination: true,
            }),
          },
        ],
      });
      // マウントターゲットが使えるようになってからインスタンスを作る（user data のマウントが失敗しないように）
      instance.node.addDependency(fileSystem.mountTargetsAvailable);
      return instance;
    };
    const instanceA = makeInstance('ServerA', 'ec2-a', azA, props.createEbsVolume);
    const instanceC = makeInstance('ServerC', 'ec2-c', azC, false);

    // ------------------------------------------------------------
    // ⑩ EBS の追加ボリューム（任意）：AZ を必ず指定する。同じ AZ のインスタンスにしか付けられない
    // ------------------------------------------------------------
    if (props.createEbsVolume) {
      const volume = new ec2.Volume(this, 'DataVolume', {
        volumeName: `${project}-ebs-a`,
        availabilityZone: azA, // ★ EBS は AZ の中のリソース。instanceA と同じ AZ にする
        size: Size.gibibytes(1),
        volumeType: ec2.EbsDeviceVolumeType.GP3, // 基準の 3,000 IOPS・125 MiB/s（容量と別に増やせる）
        encrypted: true,
        removalPolicy: RemovalPolicy.DESTROY, // 学習用：cdk destroy で消す（既定はスナップショットを残す設定もある）
      });
      // アタッチは L2 に専用のクラスがないので L1（CfnVolumeAttachment）で書く
      new ec2.CfnVolumeAttachment(this, 'DataVolumeAttachment', {
        instanceId: instanceA.instanceId,
        volumeId: volume.volumeId,
        device: '/dev/sdf',
      });
    }

    // ------------------------------------------------------------
    // ⑪ 出力：つなぐコマンド・ファイルシステム ID・バケット名
    // ------------------------------------------------------------
    new CfnOutput(this, 'FileSystemId', { value: fileSystem.fileSystemId });
    new CfnOutput(this, 'BucketName', { value: bucket.bucketName });
    new CfnOutput(this, 'ConnectServerA', { value: `aws ssm start-session --target ${instanceA.instanceId}` });
    new CfnOutput(this, 'ConnectServerC', { value: `aws ssm start-session --target ${instanceC.instanceId}` });
    if (accessPoint) {
      new CfnOutput(this, 'AccessPointMountCommand', {
        value: `sudo mount -t efs -o tls,accesspoint=${accessPoint.accessPointId} ${fileSystem.fileSystemId}:/ /mnt/desk`,
      });
    }
  }
}
