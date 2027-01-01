// 03 こもれび文庫：本の検索
import { CfnOutput, RemovalPolicy, Stack } from 'aws-cdk-lib';
import * as cr from 'aws-cdk-lib/custom-resources';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as iam from 'aws-cdk-lib/aws-iam';
import { logGroup, pythonFunction, ScenarioFactory } from '../common';

// 架空の本
const BOOKS = [
  ['B-001', 'ehon', 'くまさんのパンやさん'],
  ['B-002', 'ehon', 'よるのかいだん'],
  ['B-003', 'shizen', '海辺の生きもの手帳'],
  ['B-004', 'shizen', '雲のなまえ'],
  ['B-005', 'ryori', 'ひとり分のスープ'],
];

export const scenario03: ScenarioFactory = (scope, id, settings, props) => {
  const stack = new Stack(scope, id, props);
  const table = new dynamodb.Table(stack, 'Books', {
    tableName: 'nagisa-s03-books',
    partitionKey: { name: 'bookId', type: dynamodb.AttributeType.STRING },
    billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
    removalPolicy: RemovalPolicy.DESTROY,
  });
  table.addGlobalSecondaryIndex({
    indexName: 'byShelf',
    partitionKey: { name: 'shelf', type: dynamodb.AttributeType.STRING },
    sortKey: { name: 'bookId', type: dynamodb.AttributeType.STRING },
  });

  const fn = pythonFunction(stack, 'Search', 'nagisa-s03-search', 'book_search', {
    environment: { TABLE_NAME: table.tableName },
  });
  fn.addToRolePolicy(
    new iam.PolicyStatement({
      actions: ['dynamodb:GetItem', 'dynamodb:Query'],
      resources: [table.tableArn, ...settings.s03.readableIndexes.map((i) => `${table.tableArn}/index/${i}`)],
    }),
  );

  new cr.AwsCustomResource(stack, 'SampleBooks', {
    installLatestAwsSdk: false,
    logGroup: logGroup(stack, 'SampleBooksLogs'),
    onCreate: {
      service: 'DynamoDB',
      action: 'batchWriteItem',
      parameters: {
        RequestItems: {
          'nagisa-s03-books': BOOKS.map(([bookId, shelf, title]) => ({
            PutRequest: { Item: { bookId: { S: bookId }, shelf: { S: shelf }, title: { S: title } } },
          })),
        },
      },
      physicalResourceId: cr.PhysicalResourceId.of('nagisa-s03-sample-books'),
    },
    policy: cr.AwsCustomResourcePolicy.fromStatements([
      new iam.PolicyStatement({ actions: ['dynamodb:BatchWriteItem'], resources: [table.tableArn] }),
    ]),
  }).node.addDependency(table);

  new CfnOutput(stack, 'FunctionName', { value: fn.functionName });
  return stack;
};
