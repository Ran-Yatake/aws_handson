// ゆのか温泉ナビの「外形監視」：ブラウザでトップページを開き、表示できるかを確かめる（Synthetics canary）
// syn-nodejs-puppeteer-13.1 以降の新しい名前空間（@aws/synthetics-puppeteer）を使う
const synthetics = require('@aws/synthetics-puppeteer');
const log = require('@aws/synthetics-logger');

exports.handler = async () => {
  const url = process.env.SITE_URL;
  const page = await synthetics.getPage();

  // 1 つの「ステップ」として実行すると、ステップごとの成功・失敗と時間が記録される
  await synthetics.executeStep('open-top-page', async () => {
    const response = await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 });
    if (!response) {
      throw new Error(`応答がありません: ${url}`);
    }
    const status = response.status();
    log.info(`status=${status} url=${url}`);
    if (status < 200 || status > 299) {
      throw new Error(`ステータスコードが ${status} でした`);
    }
    // ページのタイトルに「ゆのか温泉ナビ」が入っているか（中身まで確かめる）
    const title = await page.title();
    if (!title.includes('ゆのか温泉ナビ')) {
      throw new Error(`タイトルが想定と違います: ${title}`);
    }
  });
};
