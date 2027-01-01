// ⚠️ ここから先は答えです。すべての問い合わせを解決し終わるまで、読まないでください。
//
// シナリオごとの違いは、このファイルだけにある。ほかのファイルは、受け取った値をそのまま使う。
//   asReported : お客さんから問い合わせが来たときの設定（-c fixed=false・既定）
//   repaired   : 直した後の設定（-c fixed=true）

export interface Settings {
  s01: { defaultRoute: boolean };
  s02: { rootObject?: string; readablePaths: string[] };
  s03: { readableIndexes: string[] };
  s04: { appIngressPort: number; healthCheckPath: string };
  s05: { memorySize: number; timeoutSeconds: number };
  s06: { visibilityTimeoutSeconds: number };
  s07: { allowHeaders: string[] };
  s08: { endpointSubnets: number[]; endpointObjects: string };
  s09: { decryptResource: 'alias' | 'key'; boundaryActions: string[] };
  s10: { alarmDimensions: Record<string, string>; treatMissingData: 'missing' | 'breaching' };
  final: { invokePath: string; workerEnabled: boolean; keyActions: string[]; readPrefix: string };
}

const asReported: Settings = {
  s01: { defaultRoute: false },
  s02: { rootObject: undefined, readablePaths: ['index.html', 'css/*'] },
  s03: { readableIndexes: [] },
  s04: { appIngressPort: 80, healthCheckPath: '/healthz' },
  s05: { memorySize: 128, timeoutSeconds: 3 },
  s06: { visibilityTimeoutSeconds: 3 },
  s07: { allowHeaders: ['authorization'] },
  s08: { endpointSubnets: [0], endpointObjects: '2025/*' },
  s09: { decryptResource: 'alias', boundaryActions: ['s3:GetObject'] },
  s10: { alarmDimensions: { Freezer: 'f-01' }, treatMissingData: 'missing' },
  final: { invokePath: '/*/*/order', workerEnabled: false, keyActions: ['kms:Decrypt'], readPrefix: 'receipt/' },
};

const repaired: Settings = {
  s01: { defaultRoute: true },
  s02: { rootObject: 'index.html', readablePaths: ['*'] },
  s03: { readableIndexes: ['byShelf'] },
  s04: { appIngressPort: 8080, healthCheckPath: '/health' },
  s05: { memorySize: 512, timeoutSeconds: 15 },
  s06: { visibilityTimeoutSeconds: 60 },
  s07: { allowHeaders: ['authorization', 'content-type'] },
  s08: { endpointSubnets: [0, 1], endpointObjects: '*' },
  s09: { decryptResource: 'key', boundaryActions: ['s3:GetObject', 'kms:Decrypt'] },
  s10: { alarmDimensions: { Shop: 'ekimae', Freezer: 'f-01' }, treatMissingData: 'breaching' },
  final: {
    invokePath: '/*/*/orders',
    workerEnabled: true,
    keyActions: ['kms:Decrypt', 'kms:GenerateDataKey'],
    readPrefix: 'receipts/',
  },
};

export const currentSettings = (fixed: boolean): Settings => (fixed ? repaired : asReported);
