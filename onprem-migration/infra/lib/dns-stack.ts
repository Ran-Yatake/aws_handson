import { CfnOutput, Duration, Stack, StackProps } from 'aws-cdk-lib';
import * as route53 from 'aws-cdk-lib/aws-route53';
import { Construct } from 'constructs';

export interface DnsStackProps extends StackProps {
  readonly zone: route53.IPrivateHostedZone;
  /** 注文台帳の名前が指す先 */
  readonly orders: 'old' | 'new';
}

/** 社員が使う名前 orders.asagiri.internal。行き先を変えるだけで、社員の使う URL は変わらない */
export class DnsStack extends Stack {
  constructor(scope: Construct, id: string, props: DnsStackProps) {
    super(scope, id, props);
    new route53.CnameRecord(this, 'Orders', {
      zone: props.zone,
      recordName: 'orders',
      domainName: `${props.orders}-server.${props.zone.zoneName}`,
      ttl: Duration.seconds(60), // 短いほど、切り替えが早く伝わる
    });
    new CfnOutput(this, 'OrdersPointsTo', { value: props.orders });
  }
}
