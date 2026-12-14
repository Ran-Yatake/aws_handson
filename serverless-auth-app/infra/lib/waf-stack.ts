import { CfnOutput, Stack, StackProps } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as wafv2 from 'aws-cdk-lib/aws-wafv2';

export interface WafStackProps extends StackProps {
  /** 1 つの IP アドレスから /api/ への 1 分あたりのリクエスト数の上限（10 以上） */
  readonly rateLimitPerMinute: number;
}

/**
 * CloudFront 用の WAF（ウェブ ACL）。scope: CLOUDFRONT のウェブ ACL は us-east-1 にしか作れない。
 */
export class WafStack extends Stack {
  public readonly webAclArn: string;

  constructor(scope: Construct, id: string, props: WafStackProps) {
    super(scope, id, props);

    const project = 'serverless-auth-app';
    // 各ルールの CloudWatch メトリクスとサンプルの設定（共通）
    const visibility = (name: string): wafv2.CfnWebACL.VisibilityConfigProperty => ({
      cloudWatchMetricsEnabled: true,
      metricName: name,
      sampledRequestsEnabled: true,
    });
    // AWS が用意しているマネージドルールグループを使うルール
    const managedRule = (name: string, priority: number): wafv2.CfnWebACL.RuleProperty => ({
      name,
      priority,
      overrideAction: { none: {} }, // ルールグループの判定（ブロックなど）をそのまま使う
      statement: { managedRuleGroupStatement: { vendorName: 'AWS', name } },
      visibilityConfig: visibility(name),
    });

    // ------------------------------------------------------------
    // ⑨ WAF のウェブ ACL（us-east-1）: レート制限 + マネージドルール
    // ------------------------------------------------------------
    const webAcl = new wafv2.CfnWebACL(this, 'WebAcl', {
      name: `${project}-web-acl`,
      scope: 'CLOUDFRONT',
      defaultAction: { allow: {} }, // どのルールにも当たらなければ通す
      visibilityConfig: visibility(`${project}-web-acl`),
      // ブロックしたときに返す本文（429 Too Many Requests 用）
      customResponseBodies: {
        'too-many-requests': {
          contentType: 'APPLICATION_JSON',
          content: '{"message":"too many requests (blocked by AWS WAF)"}',
        },
      },
      rules: [
        {
          // 1 つの IP から /api/ へのリクエストが、1 分間に上限を超えたらブロックする
          name: 'api-rate-limit',
          priority: 0,
          action: {
            block: { customResponse: { responseCode: 429, customResponseBodyKey: 'too-many-requests' } },
          },
          statement: {
            rateBasedStatement: {
              limit: props.rateLimitPerMinute,
              evaluationWindowSec: 60,
              aggregateKeyType: 'IP',
              // 数えるのは /api/ で始まるリクエストだけ（画面のファイルは数えない）
              scopeDownStatement: {
                byteMatchStatement: {
                  fieldToMatch: { uriPath: {} },
                  positionalConstraint: 'STARTS_WITH',
                  searchString: '/api/',
                  textTransformations: [{ priority: 0, type: 'NONE' }],
                },
              },
            },
          },
          visibilityConfig: visibility('api-rate-limit'),
        },
        // よくある攻撃（XSS・パスの悪用・大きすぎる本文など）をまとめて防ぐ
        managedRule('AWSManagedRulesCommonRuleSet', 1),
        // 既知の悪い入力（Log4j の悪用パターンなど）を防ぐ
        managedRule('AWSManagedRulesKnownBadInputsRuleSet', 2),
      ],
    });

    this.webAclArn = webAcl.attrArn;
    new CfnOutput(this, 'WebAclArn', { value: webAcl.attrArn });
  }
}
