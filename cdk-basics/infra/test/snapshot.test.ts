import * as cdk from 'aws-cdk-lib';
import { Template } from 'aws-cdk-lib/assertions';
import { BooksStage } from '../lib/books-stage';
import { devConfig, prodConfig } from '../lib/env-config';

// アセットのハッシュ（64 文字の名前）は、中身が変わるたびに変わるので、決まった文字に置き換える
expect.addSnapshotSerializer({
  test: (value) => typeof value === 'string' && /^[0-9a-f]{64}\.zip$/.test(value),
  print: () => '"<asset>.zip"',
});

test.each([
  ['開発用', devConfig],
  ['本番用', prodConfig],
])('%s のテンプレートが、前に保存したものと同じ', (_name, config) => {
  const stage = new BooksStage(new cdk.App(), 'Test', { config });
  for (const id of ['Data', 'Api']) {
    const stack = stage.node.findChild(id) as cdk.Stack;
    expect(Template.fromStack(stack).toJSON()).toMatchSnapshot(id);
  }
});
