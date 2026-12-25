import * as path from 'path';
import { CfnOutput, Duration, RemovalPolicy, Stack, StackProps, Tags } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as kms from 'aws-cdk-lib/aws-kms';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as secretsmanager from 'aws-cdk-lib/aws-secretsmanager';
import * as ssm from 'aws-cdk-lib/aws-ssm';

export interface KmsSecretsBasicsStackProps extends StackProps {
  /** KMS キーの削除待機期間（7〜30 日） */
  readonly keyPendingDays: number;
  /** KMS キーの自動ローテーションの間隔（90〜2560 日） */
  readonly keyRotationDays: number;
  /** シークレットの自動ローテーションの間隔（日） */
  readonly secretRotationDays: number;
}

export class KmsSecretsBasicsStack extends Stack {
  constructor(scope: Construct, id: string, props: KmsSecretsBasicsStackProps) {
    super(scope, id, props);

    // ------------------------------------------------------------
    // ① 共通の設定：名前の先頭とタグ
    // ------------------------------------------------------------
    const project = 'kms-secrets-basics';
    Tags.of(this).add('Project', project);

    // ------------------------------------------------------------
    // ② カスタマーマネージドキー（対称・暗号化と復号）
    // ------------------------------------------------------------
    // キーポリシーは書かない。CDK は「このアカウントの IAM ポリシーに任せる」という文だけを入れる
    const key = new kms.Key(this, 'DentalKey', {
      alias: `alias/${project}-key`,
      description: 'Aoba dental (fictional) data key for learning',
      enableKeyRotation: true,
      rotationPeriod: Duration.days(props.keyRotationDays), // 90〜2560 日
      pendingWindow: Duration.days(props.keyPendingDays), // destroy したあとの削除待機期間（7〜30 日）
      removalPolicy: RemovalPolicy.DESTROY, // 既定は RETAIN（キーが残り、課金も続く）
    });

    // ------------------------------------------------------------
    // ③ 予約データのバケット：SSE-KMS ＋ バケットキー ＋ HTTPS だけ
    // ------------------------------------------------------------
    const bucket = new s3.Bucket(this, 'RecordsBucket', {
      // バケット名は世界で重ならないように、CloudFormation に決めてもらう
      encryption: s3.BucketEncryption.KMS,
      encryptionKey: key,
      bucketKeyEnabled: true, // KMS へのリクエストを減らす
      enforceSSL: true, // aws:SecureTransport が false のリクエストを拒否するバケットポリシー
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      removalPolicy: RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });

    // ------------------------------------------------------------
    // ④ 2 つのロール：S3 だけの「受付」と、KMS も使える「歯科医師」
    // ------------------------------------------------------------
    const receptionRole = new iam.Role(this, 'ReceptionRole', {
      roleName: `${project}-reception`,
      assumedBy: new iam.AccountRootPrincipal(), // 同じアカウントの、sts:AssumeRole を許可された人
      description: 'S3 read only, without KMS permission (expected to fail)',
    });
    // わざと、S3 の権限だけを書く（grantRead を使うと kms:Decrypt も自動で付いてしまう）
    receptionRole.addToPolicy(new iam.PolicyStatement({
      actions: ['s3:GetObject', 's3:ListBucket'],
      resources: [bucket.bucketArn, bucket.arnForObjects('*')],
    }));

    const dentistRole = new iam.Role(this, 'DentistRole', {
      roleName: `${project}-dentist`,
      assumedBy: new iam.AccountRootPrincipal(),
      description: 'S3 read with KMS decrypt',
    });
    bucket.grantRead(dentistRole); // s3:GetObject* などに加えて、kms:Decrypt も付く

    // ------------------------------------------------------------
    // ⑤ シークレット：値はコードに書かず、Secrets Manager に作らせる
    // ------------------------------------------------------------
    const secret = new secretsmanager.Secret(this, 'ReminderApiSecret', {
      secretName: `${project}/reminder-api`,
      description: 'Dummy API key for a fictional reminder service',
      encryptionKey: key,
      generateSecretString: {
        secretStringTemplate: JSON.stringify({ service: 'moshimoshi-bin (fictional)' }),
        generateStringKey: 'api_key',
        passwordLength: 32,
        excludePunctuation: true,
      },
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ------------------------------------------------------------
    // ⑥ 架空のサービス「もしもし便」が受け付けるキーの台帳（ハッシュだけ）
    // ------------------------------------------------------------
    const vendorParam = new ssm.StringParameter(this, 'VendorAcceptedKeys', {
      parameterName: `/${project}/vendor/accepted-key-hashes`,
      stringValue: 'NOT-REGISTERED', // 最初のローテーションで書き換わる
      description: 'SHA-256 hashes accepted by the fictional reminder service',
    });

    // ------------------------------------------------------------
    // ⑦ ローテーション用の Lambda と、スケジュール
    // ------------------------------------------------------------
    const rotateFn = this.pythonFunction('RotateApiKey', `${project}-rotate-api-key`, 'rotate_api_key', {
      VENDOR_PARAM: vendorParam.parameterName,
    });
    vendorParam.grantRead(rotateFn);
    vendorParam.grantWrite(rotateFn);
    // シークレットの読み書き・KMS・Secrets Manager からの呼び出しの許可は、CDK が自動で付ける。
    // 作った直後に 1 回目のローテーションが走る（rotateImmediatelyOnUpdate の既定が true）
    secret.addRotationSchedule('Rotation', {
      rotationLambda: rotateFn,
      automaticallyAfter: Duration.days(props.secretRotationDays),
    });

    // ------------------------------------------------------------
    // ⑧ リマインドを送る Lambda（シークレットを読む側）
    // ------------------------------------------------------------
    const reminderFn = this.pythonFunction('SendReminder', `${project}-send-reminder`, 'send_reminder', {
      SECRET_ID: secret.secretName,
      VENDOR_PARAM: vendorParam.parameterName,
      SIGNATURE_PARAM: '', // SecureString は CloudFormation では作れないので、CDK 版では使わない
      CACHE_SECONDS: '60',
    });
    secret.grantRead(reminderFn); // GetSecretValue に加えて、kms:Decrypt も付く
    vendorParam.grantRead(reminderFn);

    // ------------------------------------------------------------
    // ⑨ 出力：動作確認に使う名前とコマンド
    // ------------------------------------------------------------
    new CfnOutput(this, 'KeyId', { value: key.keyId });
    new CfnOutput(this, 'BucketName', { value: bucket.bucketName });
    new CfnOutput(this, 'UploadCommand', {
      value: `python s3_encryption_demo.py upload --bucket ${bucket.bucketName} --key alias/${project}-key`,
    });
    new CfnOutput(this, 'ReadAsReceptionCommand', {
      value: `python s3_encryption_demo.py read --bucket ${bucket.bucketName} --role ${receptionRole.roleName}`,
    });
    new CfnOutput(this, 'ReadAsDentistCommand', {
      value: `python s3_encryption_demo.py read --bucket ${bucket.bucketName} --role ${dentistRole.roleName}`,
    });
    new CfnOutput(this, 'ReminderFunctionName', { value: reminderFn.functionName });
  }

  /** Python 3.12 の関数と、保持期間 1 週間のロググループをセットで作る */
  private pythonFunction(id: string, name: string, dir: string, environment: Record<string, string>): lambda.Function {
    const logGroup = new logs.LogGroup(this, `${id}Logs`, {
      logGroupName: `/aws/lambda/${name}`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    return new lambda.Function(this, id, {
      functionName: name,
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'app.handler',
      code: lambda.Code.fromAsset(path.join(__dirname, '..', '..', 'lambda', dir)),
      timeout: Duration.seconds(30),
      memorySize: 128,
      environment,
      logGroup,
    });
  }
}
