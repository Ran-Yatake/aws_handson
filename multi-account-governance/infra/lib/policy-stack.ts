import { readFileSync } from 'fs';
import { join } from 'path';
import { CfnOutput, Stack, StackProps } from 'aws-cdk-lib';
import { CfnPolicy } from 'aws-cdk-lib/aws-organizations';
import { Construct } from 'constructs';

export interface PolicyStackProps extends StackProps {
  readonly orgId: string;
  readonly baselineTargets: string[];
  readonly regionTargets: string[];
  readonly costTargets: string[];
  readonly createRcp: boolean;
  readonly rcpTargets: string[];
  readonly createEc2Policy: boolean;
  readonly ec2PolicyTargets: string[];
}

/**
 * ③ 付け先（カンマ区切り）を調べる。OU の ID だけを通す。
 *    ルート（r-…）やアカウントの番号を書いたときは、デプロイの前に止める。
 *    いきなり組織の全体に付ける事故を、コードで防ぐ。
 */
export function parseTargets(name: string, text: string): string[] {
  const ids = text.split(',').map((s) => s.trim()).filter((s) => s.length > 0);
  for (const id of ids) {
    if (!/^ou-[0-9a-z]{4,32}-[0-9a-z]{8,32}$/.test(id)) {
      throw new Error(`${name} には、OU の ID（ou- で始まる文字列）だけを書いてください: ${id}`);
    }
  }
  return ids;
}

export class PolicyStack extends Stack {
  constructor(scope: Construct, id: string, props: PolicyStackProps) {
    super(scope, id, props);

    // ④ policies/ の JSON を読む。手元の判定ツール（policy_lab.py）と、同じファイルを使う
    const load = (path: string): object => {
      const text = readFileSync(join(__dirname, '..', '..', 'policies', path), 'utf-8');
      return JSON.parse(text.split('o-exampleorgid').join(props.orgId));
    };

    // ⑤ SCP。付け先が空なら「作るだけ」で、まだだれにも効かない
    const policies: CfnPolicy[] = [
      new CfnPolicy(this, 'GuardBaseline', {
        name: 'suzukake-guard-baseline',
        description: 'Protect trails, block long-lived access keys, protect the org admin role',
        type: 'SERVICE_CONTROL_POLICY',
        content: load('scp/guard-baseline.json'),
        targetIds: props.baselineTargets,
      }),
      new CfnPolicy(this, 'GuardRegion', {
        name: 'suzukake-guard-region',
        description: 'Allow only Tokyo and N. Virginia (global services are excluded)',
        type: 'SERVICE_CONTROL_POLICY',
        content: load('scp/guard-region.json'),
        targetIds: props.regionTargets,
      }),
      new CfnPolicy(this, 'GuardCost', {
        name: 'suzukake-guard-cost',
        description: 'Allow only small EC2 instances',
        type: 'SERVICE_CONTROL_POLICY',
        content: load('scp/guard-cost.json'),
        targetIds: props.costTargets,
      }),
    ];

    // ⑥ RCP（先に、組織で RCP を有効にしておく）
    if (props.createRcp) {
      policies.push(
        new CfnPolicy(this, 'GuardS3', {
          name: 'suzukake-guard-s3',
          description: 'S3: only principals in this organization, only TLS',
          type: 'RESOURCE_CONTROL_POLICY',
          content: load('rcp/guard-s3.json'),
          targetIds: props.rcpTargets,
        }),
      );
    }

    // ⑦ EC2 の宣言型ポリシー（先に、組織で EC2 のポリシーを有効にしておく）
    if (props.createEc2Policy) {
      policies.push(
        new CfnPolicy(this, 'Ec2Baseline', {
          name: 'suzukake-ec2-baseline',
          description: 'IMDSv2 by default, no public snapshots, no new public AMIs',
          type: 'DECLARATIVE_POLICY_EC2',
          content: load('declarative/ec2-baseline.json'),
          targetIds: props.ec2PolicyTargets,
        }),
      );
    }

    // ⑧ 1 つずつ順番に作る（組織への変更が重なると、エラーになることがあるため）
    policies.forEach((p, i) => {
      if (i > 0) p.addResourceDependency(policies[i - 1]);
    });

    for (const p of policies) {
      new CfnOutput(this, `${p.node.id}Id`, { value: p.attrId, description: p.name });
    }
  }
}
