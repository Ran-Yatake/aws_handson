// CDK のコードを読むために必要な、TypeScript の書き方だけを集めました。
// AWS にはつながりません。教材のいちばん上のフォルダで、次のように動かします。
//   npx ts-node samples/ts-basics.ts

// ① import：ほかのファイルやライブラリの道具を、名前を付けて使えるようにする
import * as path from 'path';

// ② const：名前を付ける。後から別のものに付け替えることはできない
const storeName = 'みかづき書店';
const bookCount = 6;

// ③ テンプレート文字列：` で囲むと、${ } の中に値を入れられる
console.log(`${storeName} には本が ${bookCount} 冊あります`);

// ④ オブジェクト：名前と値の組を { } でまとめたもの。CDK の設定は、ほとんどこの形
const shelf = { genre: '科学', maxBooks: 20 };
console.log(shelf.genre, shelf.maxBooks);

// ⑤ interface：オブジェクトの形（どんな名前の、どんな型の値が入るか）の約束
interface BookProps {
  readonly title: string; // readonly：後から書き換えられない
  readonly price: number;
  readonly comment?: string; // ?：なくてもよい
}

// ⑥ class：もの（部品）の設計図
class Item {
  constructor(public readonly id: string) {}
}

// ⑦ extends：ほかの設計図をもとにして、付け足す
class Book extends Item {
  public readonly label: string;

  // ⑧ constructor：new されたときに 1 回だけ動く
  constructor(id: string, props: BookProps) {
    super(id); // ⑨ super：もとの設計図の constructor を先に動かす
    // ⑩ ??：左が「ない」ときだけ、右を使う（省略されたときの既定の値）
    const comment = props.comment ?? 'おすすめの言葉は準備中';
    this.label = `${props.title}（${props.price} 円）${comment}`; // ⑪ this：この部品自身
  }
}

// ⑫ new：設計図から、実物を 1 つ作る
const moon = new Book('moon-cafe', { title: '月の裏側の喫茶店', price: 1650 });
const star = new Book('star-map', { title: 'はじめての星図', price: 1980, comment: '夏の夜に' });

// ⑬ for … of：並んでいるものを、1 つずつ取り出す
for (const book of [moon, star]) {
  console.log(book.id, book.label);
}

// ⑭ 条件 ? A : B ：条件が正しければ A、そうでなければ B
const isProd = false;
console.log(isProd ? 'データを残す' : 'データも消す');

// ⑮ path.join と __dirname：このファイルのある場所をもとにして、ほかの場所を表す
console.log(path.basename(path.join(__dirname, '../infra')));
