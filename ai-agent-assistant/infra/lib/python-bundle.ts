import { spawnSync } from 'child_process';
import * as fs from 'fs';
import * as path from 'path';
import { AssetHashType, AssetOptions, DockerImage, FileSystem } from 'aws-cdk-lib';

const ROOT = path.join(__dirname, '..', '..');

/** いま使っている Python を探す。環境変数 PYTHON があれば、それを使う */
function findPython(): string {
  const names = process.env.PYTHON ? [process.env.PYTHON] : ['python', 'python3'];
  const found = names.find((name) => spawnSync(name, ['-m', 'pip', '--version'], { stdio: 'ignore' }).status === 0);
  if (!found) {
    throw new Error('pip を使える Python が見つかりません。.venv を有効にしてから、もう一度実行してください（02 章）。');
  }
  return found;
}

/**
 * Python のコードを、アップロードする 1 つのフォルダにまとめる（Docker は使わない）。
 *
 * @param source       いちばん上に置くもの（agent または lambda/approvals）
 * @param withPackages true なら、agent/requirements.txt のライブラリも一緒に入れる
 */
export function pythonBundle(source: string, withPackages: boolean): { path: string; options: AssetOptions } {
  const src = path.join(ROOT, source);
  const facility = path.join(ROOT, 'agent', 'facility');
  const exclude = ['__pycache__', '*.pyc'];
  return {
    path: src,
    options: {
      // コードが変わったときだけ、作り直してアップロードする
      assetHashType: AssetHashType.CUSTOM,
      assetHash: [src, facility].map((dir) => FileSystem.fingerprint(dir, { exclude })).join('-'),
      bundling: {
        image: DockerImage.fromRegistry('not-used'),
        local: {
          tryBundle(out: string): boolean {
            const filter = (file: string) => !file.includes('__pycache__');
            fs.cpSync(src, out, { recursive: true, filter });
            fs.cpSync(facility, path.join(out, 'facility'), { recursive: true, filter });
            if (withPackages) {
              const r = spawnSync(
                findPython(),
                ['-m', 'pip', 'install', '-q', '--no-compile', '--disable-pip-version-check',
                  '--target', out, '-r', path.join(src, 'requirements.txt')],
                { stdio: ['ignore', process.stderr, process.stderr] },
              );
              if (r.status !== 0) {
                throw new Error('ライブラリを集められませんでした。インターネットにつながっているか確かめてください。');
              }
            }
            return true;
          },
        },
      },
    },
  };
}
