import * as cdk from 'aws-cdk-lib';
import { Template } from 'aws-cdk-lib/assertions';
import { BooksStack } from '../lib/books-stack';

// ① アセットのハッシュ（64 文字の名前）は、中身が変わるたびに変わるので、決まった文字に置き換える
expect.addSnapshotSerializer({
  test: (value) => typeof value === 'string' && /^[0-9a-f]{64}\.zip$/.test(value),
  print: () => '"<asset>.zip"',
});

// ② 前に保存したテンプレートと、丸ごと比べる
test('テンプレートが、前に保存したものと同じ', () => {
  const stack = new BooksStack(new cdk.App(), 'TestStack');
  expect(Template.fromStack(stack).toJSON()).toMatchSnapshot();
});
