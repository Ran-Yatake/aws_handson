// 01 かもめベーカリー：EC2 の Web サイト
import * as fs from 'fs';
import * as path from 'path';
import { CfnOutput, Fn, Stack } from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import { ROOT, ScenarioFactory, webServer } from '../common';

export const scenario01: ScenarioFactory = (scope, id, settings, props) => {
  const stack = new Stack(scope, id, props);
  const name = (value: string) => [{ key: 'Name', value }];

  const vpc = new ec2.CfnVPC(stack, 'Vpc', {
    cidrBlock: '10.1.0.0/16',
    enableDnsHostnames: true,
    enableDnsSupport: true,
    tags: name('nagisa-s01-vpc'),
  });
  const igw = new ec2.CfnInternetGateway(stack, 'Igw', { tags: name('nagisa-s01-igw') });
  const attachment = new ec2.CfnVPCGatewayAttachment(stack, 'IgwAttachment', {
    vpcId: vpc.ref,
    internetGatewayId: igw.ref,
  });
  const subnet = new ec2.CfnSubnet(stack, 'WebSubnet', {
    vpcId: vpc.ref,
    cidrBlock: '10.1.1.0/24',
    availabilityZone: Fn.select(0, Fn.getAzs()),
    tags: name('nagisa-s01-web-subnet'),
  });
  const routeTable = new ec2.CfnRouteTable(stack, 'WebRouteTable', { vpcId: vpc.ref, tags: name('nagisa-s01-web-rt') });
  new ec2.CfnSubnetRouteTableAssociation(stack, 'WebRouteTableAssociation', {
    subnetId: subnet.ref,
    routeTableId: routeTable.ref,
  });
  if (settings.s01.defaultRoute) {
    new ec2.CfnRoute(stack, 'WebRoute', {
      routeTableId: routeTable.ref,
      destinationCidrBlock: '0.0.0.0/0',
      gatewayId: igw.ref,
    }).addResourceDependency(attachment);
  }
  const sg = new ec2.CfnSecurityGroup(stack, 'WebSecurityGroup', {
    vpcId: vpc.ref,
    groupName: 'nagisa-s01-web-sg',
    groupDescription: 'Kamome Bakery web server',
    securityGroupIngress: [{ ipProtocol: 'tcp', fromPort: 80, toPort: 80, cidrIp: '0.0.0.0/0', description: 'HTTP' }],
    tags: name('nagisa-s01-web-sg'),
  });
  const web = webServer(stack, {
    name: 'nagisa-s01-web',
    subnetId: subnet.ref,
    securityGroupId: sg.attrGroupId,
    port: 80,
    files: { 'index.html': fs.readFileSync(path.join(ROOT, 'site/s01/index.html'), 'utf-8') },
  });
  web.addResourceDependency(attachment); // パブリック IP は、VPC にインターネットゲートウェイが付いてから割り当てる

  new CfnOutput(stack, 'SiteUrl', { value: `http://${web.attrPublicIp}/` });
  return stack;
};
