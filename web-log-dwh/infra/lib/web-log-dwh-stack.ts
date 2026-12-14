import * as fs from 'fs';
import * as path from 'path';
import { Aws, CfnOutput, Duration, Fn, RemovalPolicy, Size, Stack, StackProps } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as athena from 'aws-cdk-lib/aws-athena';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as firehose from 'aws-cdk-lib/aws-kinesisfirehose';
import * as glue from 'aws-cdk-lib/aws-glue';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as redshiftserverless from 'aws-cdk-lib/aws-redshiftserverless';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as secretsmanager from 'aws-cdk-lib/aws-secretsmanager';
import * as apigwv2 from 'aws-cdk-lib/aws-apigatewayv2';
import { HttpLambdaIntegration } from 'aws-cdk-lib/aws-apigatewayv2-integrations';

/** アクセスログ 1 行の項目（Firehose の Parquet 変換と Redshift のテーブルで同じ順番を使う） */
export const LOG_COLUMNS: { name: string; type: string; comment: string }[] = [
  { name: 'ts', type: 'string', comment: 'アクセス日時（日本時間）例: 2026-12-01 21:15:03' },
  { name: 'visitor_id', type: 'string', comment: 'ブラウザごとの ID（Cookie）' },
  { name: 'session_id', type: 'string', comment: '1 回の訪問の ID' },
  { name: 'user_id', type: 'string', comment: 'ログイン中の会員 ID（未ログインは null）' },
  { name: 'method', type: 'string', comment: 'HTTP メソッド' },
  { name: 'path', type: 'string', comment: 'URL のパス' },
  { name: 'page_type', type: 'string', comment: 'ページの種類（top / product / cart など）' },
  { name: 'status', type: 'int', comment: 'HTTP ステータスコード' },
  { name: 'bytes', type: 'int', comment: 'レスポンスのバイト数' },
  { name: 'response_ms', type: 'int', comment: '応答時間（ミリ秒）' },
  { name: 'referrer', type: 'string', comment: 'リファラ（直前のページ）' },
  { name: 'user_agent', type: 'string', comment: 'ブラウザの User-Agent' },
  { name: 'device', type: 'string', comment: 'pc / mobile / tablet / bot' },
  { name: 'ip', type: 'string', comment: '接続元 IP（ドキュメント用アドレス or 末尾を 0 にしたもの）' },
  { name: 'source', type: 'string', comment: 'generator（生成ツール）または live（自作サイト）' },
];

export class WebLogDwhStack extends Stack {
  constructor(scope: Construct, id: string, props?: StackProps) {
    super(scope, id, props);

    const project = 'weblog-dwh';
    const databaseName = 'weblog_db';

    // ------------------------------------------------------------
    // ① S3: データレイク本体と、Athena のクエリ結果の置き場所
    // ------------------------------------------------------------
    const dataBucket = new s3.Bucket(this, 'DataBucket', {
      bucketName: `${project}-data-${Aws.ACCOUNT_ID}`,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      enforceSSL: true,
      lifecycleRules: [{ prefix: 'errors/', expiration: Duration.days(7) }], // 変換に失敗したレコードは 7 日で消す
      removalPolicy: RemovalPolicy.DESTROY,
      autoDeleteObjects: true, // cdk destroy で中身ごと消す（学習用）
    });

    const resultsBucket = new s3.Bucket(this, 'AthenaResultsBucket', {
      bucketName: `${project}-athena-results-${Aws.ACCOUNT_ID}`,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      enforceSSL: true,
      lifecycleRules: [{ expiration: Duration.days(7) }], // クエリ結果は 7 日で自動削除
      removalPolicy: RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });

    // ------------------------------------------------------------
    // ② Glue Data Catalog: データベースと「Firehose が Parquet に変換するときの設計図」テーブル
    // ------------------------------------------------------------
    const database = new glue.CfnDatabase(this, 'Database', {
      catalogId: Aws.ACCOUNT_ID,
      databaseInput: { name: databaseName, description: 'Web アクセスログのデータレイク' },
    });

    const schemaTable = new glue.CfnTable(this, 'FirehoseSchemaTable', {
      catalogId: Aws.ACCOUNT_ID,
      databaseName,
      tableInput: {
        name: 'firehose_schema',
        description: 'Firehose の Parquet 変換が使うスキーマ（データは入っていない。分析には使わない）',
        tableType: 'EXTERNAL_TABLE',
        storageDescriptor: {
          columns: LOG_COLUMNS.map((c) => ({ name: c.name, type: c.type, comment: c.comment })),
          location: `s3://${dataBucket.bucketName}/schema-only/`,
        },
      },
    });
    schemaTable.node.addDependency(database);

    // ------------------------------------------------------------
    // ③ ④ Amazon Data Firehose: Parquet 用と JSON 用の 2 本
    //    どちらも「ログの ts の日付」で dt=YYYY-MM-DD/ に振り分ける（動的パーティショニング）
    // ------------------------------------------------------------
    const firehoseLogGroup = (name: string) =>
      new logs.LogGroup(this, `${name}FirehoseLogs`, {
        logGroupName: `/aws/kinesisfirehose/${project}-${name.toLowerCase()}`,
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: RemovalPolicy.DESTROY,
      });

    // ts = "2026-12-01 21:15:03" の先頭 10 文字（日付）をパーティションのキー dt にする
    const extractDt = firehose.MetadataExtractionProcessor.jq16({ dt: '.ts[0:10]' });

    // ③ Parquet 用：JSON → Parquet（列指向・Snappy 圧縮）に変換して保存
    const parquetStream = new firehose.DeliveryStream(this, 'ParquetStream', {
      deliveryStreamName: `${project}-parquet`,
      destination: new firehose.S3Bucket(dataBucket, {
        dataOutputPrefix: 'parquet/dt=!{partitionKeyFromQuery:dt}/',
        errorOutputPrefix: 'errors/parquet/!{firehose:error-output-type}/!{timestamp:yyyy-MM-dd}/',
        bufferingSize: Size.mebibytes(64), // 形式変換・動的パーティショニングでは 64 MiB 以上が必須
        bufferingInterval: Duration.seconds(60), // 64 MiB たまるか、60 秒たったら書き出す
        dynamicPartitioning: { enabled: true },
        processors: [extractDt],
        dataFormatConversion: {
          schemaConfiguration: firehose.SchemaConfiguration.fromCfnTable(schemaTable, { region: Aws.REGION }),
          inputFormat: firehose.InputFormat.OPENX_JSON,
          outputFormat: new firehose.ParquetOutputFormat({ compression: firehose.ParquetCompression.SNAPPY }),
        },
        fileExtension: '.parquet',
        loggingConfig: new firehose.EnableLogging(firehoseLogGroup('Parquet')),
      }),
    });

    // ④ JSON 用：比較のため、受け取った JSON をそのまま（無圧縮・1 行 1 レコード）保存
    const jsonStream = new firehose.DeliveryStream(this, 'JsonStream', {
      deliveryStreamName: `${project}-json`,
      destination: new firehose.S3Bucket(dataBucket, {
        dataOutputPrefix: 'json/dt=!{partitionKeyFromQuery:dt}/',
        errorOutputPrefix: 'errors/json/!{firehose:error-output-type}/!{timestamp:yyyy-MM-dd}/',
        bufferingSize: Size.mebibytes(64),
        bufferingInterval: Duration.seconds(60),
        dynamicPartitioning: { enabled: true },
        processors: [extractDt, new firehose.AppendDelimiterToRecordProcessor()], // 1 レコードごとに改行を入れる
        compression: firehose.Compression.UNCOMPRESSED,
        fileExtension: '.json',
        loggingConfig: new firehose.EnableLogging(firehoseLogGroup('Json')),
      }),
    });

    // ------------------------------------------------------------
    // ⑤ Glue Crawler: S3 のファイルを調べて、テーブルとパーティションを自動で作る
    // ------------------------------------------------------------
    const crawlerRole = new iam.Role(this, 'CrawlerRole', {
      roleName: `${project}-crawler-role`,
      assumedBy: new iam.ServicePrincipal('glue.amazonaws.com'),
      managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('service-role/AWSGlueServiceRole')],
    });
    dataBucket.grantRead(crawlerRole);

    const crawler = new glue.CfnCrawler(this, 'Crawler', {
      name: `${project}-crawler`,
      description: 'parquet/ と json/ をクロールして access_logs_parquet / access_logs_json を作る',
      role: crawlerRole.roleArn,
      databaseName,
      tablePrefix: 'access_logs_',
      targets: {
        s3Targets: [{ path: `s3://${dataBucket.bucketName}/parquet/` }, { path: `s3://${dataBucket.bucketName}/json/` }],
      },
      schemaChangePolicy: { updateBehavior: 'UPDATE_IN_DATABASE', deleteBehavior: 'LOG' },
      // パーティションごとに列の型がずれないよう、パーティションはテーブルのスキーマを引き継ぐ
      configuration: JSON.stringify({
        Version: 1.0,
        CrawlerOutput: { Partitions: { AddOrUpdateBehavior: 'InheritFromTable' } },
      }),
      // スケジュールなし（学生が手動で実行する）
    });
    crawler.node.addDependency(database);

    // ------------------------------------------------------------
    // ⑥ Athena: ワークグループ（結果の保存先・スキャン量の上限）と保存済みクエリ
    // ------------------------------------------------------------
    const workGroupName = `${project}-wg`;
    const workGroup = new athena.CfnWorkGroup(this, 'WorkGroup', {
      name: workGroupName,
      description: 'Web アクセスログ分析用（1 クエリ 1 GB までに制限）',
      recursiveDeleteOption: true, // 保存済みクエリや履歴があっても削除できるように
      workGroupConfiguration: {
        enforceWorkGroupConfiguration: true, // 利用者が結果の保存先を勝手に変えられない
        bytesScannedCutoffPerQuery: 1024 * 1024 * 1024, // 1 クエリで 1 GB を超えてスキャンしたら自動で止める
        publishCloudWatchMetricsEnabled: true,
        engineVersion: { selectedEngineVersion: 'Athena engine version 3' },
        resultConfiguration: { outputLocation: `s3://${resultsBucket.bucketName}/results/` },
      },
    });

    // sql/athena/*.sql を「保存済みクエリ」として登録する（ファイル名の昇順）
    const sqlDir = path.join(__dirname, '..', '..', 'sql', 'athena');
    for (const file of fs.readdirSync(sqlDir).filter((f) => f.endsWith('.sql')).sort()) {
      const sql = fs.readFileSync(path.join(sqlDir, file), 'utf-8');
      const title = (sql.split('\n')[0] ?? '').replace(/^--\s*/, '').trim() || file;
      const query = new athena.CfnNamedQuery(this, `Query${file.replace(/[^A-Za-z0-9]/g, '')}`, {
        name: `${file.replace('.sql', '')} ${title}`.slice(0, 128),
        database: databaseName,
        workGroup: workGroupName,
        queryString: sql,
      });
      query.node.addDependency(workGroup);
    }

    // ------------------------------------------------------------
    // ⑦ 自作サイト「ほしぞら雑貨店」: API Gateway (HTTP API) + Lambda
    //    ページを返すたびに、アクセスログを 2 本の Firehose に送る
    // ------------------------------------------------------------
    const siteFunction = new lambda.Function(this, 'SiteFunction', {
      functionName: `${project}-site`,
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'app.handler',
      code: lambda.Code.fromAsset(path.join(__dirname, '..', '..', 'lambda', 'site')),
      timeout: Duration.seconds(10),
      memorySize: 256,
      environment: {
        PARQUET_STREAM: parquetStream.deliveryStreamName,
        JSON_STREAM: jsonStream.deliveryStreamName,
      },
      logGroup: new logs.LogGroup(this, 'SiteLogs', {
        logGroupName: `/aws/lambda/${project}-site`,
        retention: logs.RetentionDays.ONE_WEEK,
        removalPolicy: RemovalPolicy.DESTROY,
      }),
    });
    parquetStream.grantPutRecords(siteFunction);
    jsonStream.grantPutRecords(siteFunction);

    // 注意: 学習用のため認証なし。URL を他人に公開しないこと。
    const siteApi = new apigwv2.HttpApi(this, 'SiteApi', {
      apiName: `${project}-site`,
      defaultIntegration: new HttpLambdaIntegration('SiteIntegration', siteFunction), // どの URL でもこの Lambda へ
    });

    // ------------------------------------------------------------
    // ⑧ Amazon Redshift Serverless: 比較用の DWH
    // ------------------------------------------------------------
    // ⑧-1 VPC: 3 つの AZ にプライベートなサブネット（NAT ゲートウェイなし＝時間課金なし）
    const vpc = new ec2.Vpc(this, 'Vpc', {
      vpcName: `${project}-vpc`,
      ipAddresses: ec2.IpAddresses.cidr('10.20.0.0/16'),
      availabilityZones: [0, 1, 2].map((i) => Fn.select(i, Fn.getAzs())),
      natGateways: 0,
      subnetConfiguration: [{ name: 'redshift', subnetType: ec2.SubnetType.PRIVATE_ISOLATED, cidrMask: 24 }],
    });
    const redshiftSg = new ec2.SecurityGroup(this, 'RedshiftSg', {
      vpc,
      securityGroupName: `${project}-redshift-sg`,
      description: 'Redshift Serverless workgroup (no inbound rules)',
    });

    // ⑧-2 Redshift が S3 と Glue Data Catalog を読むための IAM ロール（COPY と Spectrum で使う）
    const redshiftRole = new iam.Role(this, 'RedshiftRole', {
      roleName: `${project}-redshift-role`,
      assumedBy: new iam.ServicePrincipal('redshift.amazonaws.com'),
    });
    dataBucket.grantRead(redshiftRole);
    redshiftRole.addToPolicy(
      new iam.PolicyStatement({
        actions: ['glue:GetDatabase', 'glue:GetDatabases', 'glue:GetTable', 'glue:GetTables', 'glue:GetPartition', 'glue:GetPartitions', 'glue:BatchGetPartition'],
        resources: [
          `arn:${Aws.PARTITION}:glue:${Aws.REGION}:${Aws.ACCOUNT_ID}:catalog`,
          `arn:${Aws.PARTITION}:glue:${Aws.REGION}:${Aws.ACCOUNT_ID}:database/${databaseName}`,
          `arn:${Aws.PARTITION}:glue:${Aws.REGION}:${Aws.ACCOUNT_ID}:table/${databaseName}/*`,
        ],
      }),
    );

    // ⑧-3 管理者ユーザー admin のパスワード（自動生成して Secrets Manager に保存）
    const adminSecret = new secretsmanager.Secret(this, 'RedshiftAdminSecret', {
      secretName: `${project}/redshift-admin`,
      description: 'Redshift Serverless の管理者ユーザー admin のパスワード',
      generateSecretString: {
        secretStringTemplate: JSON.stringify({ username: 'admin' }),
        generateStringKey: 'password',
        passwordLength: 20,
        requireEachIncludedType: true, // 大文字・小文字・数字を必ず含める（Redshift の要件）
        excludeCharacters: '"\'\\/@`:% ', // Redshift のパスワードに使えない文字などを除く
      },
      removalPolicy: RemovalPolicy.DESTROY,
    });

    // ⑧-4 名前空間（データベース・ユーザー・権限の入れ物）
    const namespace = new redshiftserverless.CfnNamespace(this, 'Namespace', {
      namespaceName: project,
      dbName: 'dev',
      adminUsername: 'admin',
      adminUserPassword: adminSecret.secretValueFromJson('password').unsafeUnwrap(), // CloudFormation の動的参照になる（平文は残らない）
      iamRoles: [redshiftRole.roleArn],
      defaultIamRoleArn: redshiftRole.roleArn, // SQL で IAM_ROLE default と書ける
    });
    namespace.applyRemovalPolicy(RemovalPolicy.DESTROY);

    // ⑧-5 ワークグループ（計算資源）。ベース容量は最小の 4 RPU
    const redshiftWorkgroup = new redshiftserverless.CfnWorkgroup(this, 'Workgroup', {
      workgroupName: project,
      namespaceName: project,
      baseCapacity: 4,
      publiclyAccessible: false,
      subnetIds: vpc.isolatedSubnets.map((s) => s.subnetId),
      securityGroupIds: [redshiftSg.securityGroupId],
    });
    redshiftWorkgroup.node.addDependency(namespace);
    redshiftWorkgroup.applyRemovalPolicy(RemovalPolicy.DESTROY);

    // ------------------------------------------------------------
    // ⑨ 出力: 次の手順で使う値
    // ------------------------------------------------------------
    new CfnOutput(this, 'DataBucketName', { value: dataBucket.bucketName });
    new CfnOutput(this, 'AthenaResultsBucketName', { value: resultsBucket.bucketName });
    new CfnOutput(this, 'ParquetStreamName', { value: parquetStream.deliveryStreamName });
    new CfnOutput(this, 'JsonStreamName', { value: jsonStream.deliveryStreamName });
    new CfnOutput(this, 'CrawlerName', { value: crawler.ref });
    new CfnOutput(this, 'AthenaWorkGroup', { value: workGroupName });
    new CfnOutput(this, 'SiteUrl', { value: `${siteApi.apiEndpoint}/` });
    new CfnOutput(this, 'RedshiftWorkgroupName', { value: redshiftWorkgroup.workgroupName });
    new CfnOutput(this, 'RedshiftRoleArn', { value: redshiftRole.roleArn });
    new CfnOutput(this, 'RedshiftAdminSecretName', { value: adminSecret.secretName });
  }
}
