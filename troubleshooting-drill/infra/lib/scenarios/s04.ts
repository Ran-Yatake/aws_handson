// 04 みなと食堂：ALB の後ろの Web サーバー
import * as fs from 'fs';
import * as path from 'path';
import { CfnOutput, Duration, Stack } from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as elbv2 from 'aws-cdk-lib/aws-elasticloadbalancingv2';
import * as targets from 'aws-cdk-lib/aws-elasticloadbalancingv2-targets';
import { ROOT, ScenarioFactory, webServer } from '../common';

const APP_PORT = 8080;

export const scenario04: ScenarioFactory = (scope, id, settings, props) => {
  const stack = new Stack(scope, id, props);
  const vpc = new ec2.Vpc(stack, 'Vpc', {
    vpcName: 'nagisa-s04-vpc',
    ipAddresses: ec2.IpAddresses.cidr('10.4.0.0/16'),
    maxAzs: 2,
    natGateways: 0,
    subnetConfiguration: [{ name: 'public', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 }],
  });
  const albSg = new ec2.SecurityGroup(stack, 'AlbSecurityGroup', {
    vpc,
    securityGroupName: 'nagisa-s04-alb-sg',
    description: 'Minato Diner load balancer',
  });
  const webSg = new ec2.SecurityGroup(stack, 'WebSecurityGroup', {
    vpc,
    securityGroupName: 'nagisa-s04-web-sg',
    description: 'Minato Diner web server',
  });
  webSg.addIngressRule(albSg, ec2.Port.tcp(settings.s04.appIngressPort), 'from load balancer');

  const files = Object.fromEntries(
    ['index.html', 'health'].map((f) => [f, fs.readFileSync(path.join(ROOT, 'site/s04', f), 'utf-8')]),
  );
  const web = webServer(stack, {
    name: 'nagisa-s04-web',
    subnetId: vpc.publicSubnets[0].subnetId,
    securityGroupId: webSg.securityGroupId,
    port: APP_PORT,
    files,
  });
  web.node.addDependency(vpc.internetConnectivityEstablished);

  const alb = new elbv2.ApplicationLoadBalancer(stack, 'Alb', {
    loadBalancerName: 'nagisa-s04-alb',
    vpc,
    internetFacing: true,
    securityGroup: albSg,
    vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC },
  });
  const listener = alb.addListener('Http', { port: 80, open: true });
  listener.addTargetGroups('Web', {
    targetGroups: [
      new elbv2.ApplicationTargetGroup(stack, 'WebTargets', {
        targetGroupName: 'nagisa-s04-web',
        vpc,
        port: APP_PORT,
        protocol: elbv2.ApplicationProtocol.HTTP,
        targets: [new targets.InstanceIdTarget(web.ref, APP_PORT)],
        deregistrationDelay: Duration.seconds(10),
        healthCheck: {
          path: settings.s04.healthCheckPath,
          interval: Duration.seconds(10),
          timeout: Duration.seconds(5),
          healthyThresholdCount: 2,
          unhealthyThresholdCount: 2,
        },
      }),
    ],
  });

  new CfnOutput(stack, 'SiteUrl', { value: `http://${alb.loadBalancerDnsName}/` });
  return stack;
};
