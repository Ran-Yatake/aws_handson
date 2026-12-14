import * as crypto from 'crypto';
import { Aws, RemovalPolicy, Stack } from 'aws-cdk-lib';
import { Construct } from 'constructs';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as lex from 'aws-cdk-lib/aws-lex';
import * as logs from 'aws-cdk-lib/aws-logs';

export interface ReservationBotProps {
  readonly project: string;
  /** Lex のコードフック（予約の照会・変更）を受け持つ Lambda */
  readonly hookFn: lambda.IFunction;
  /** Lex が単独で話すとき（テストウィンドウなど）の声。Connect では問い合わせフローの声が使われる */
  readonly voiceId: string;
}

// メッセージ 1 つを Lex の形にする小さな部品
const say = (text: string): lex.CfnBot.MessageGroupProperty => ({
  message: { plainTextMessage: { value: text } },
});
const prompt = (text: string, maxRetries = 2): lex.CfnBot.PromptSpecificationProperty => ({
  messageGroupsList: [say(text)],
  maxRetries,
  allowInterrupt: true,
});
const utterances = (...texts: string[]): lex.CfnBot.SampleUtteranceProperty[] => texts.map((utterance) => ({ utterance }));

/**
 * ⑥〜⑦ Amazon Lex V2 の予約受付ボット（日本語 ja_JP）と、バージョン・エイリアス
 */
export class ReservationBot extends Construct {
  readonly bot: lex.CfnBot;
  readonly alias: lex.CfnBotAlias;
  /** Connect の問い合わせフローに書くエイリアスの ARN */
  readonly aliasArn: string;

  constructor(scope: Construct, id: string, props: ReservationBotProps) {
    super(scope, id);
    const { project } = props;

    // ------------------------------------------------------------
    // ⑥-a ボットのロール（Polly で声を作る・会話ログを書く）
    // ------------------------------------------------------------
    const conversationLogs = new logs.LogGroup(this, 'ConversationLogs', {
      logGroupName: `/aws/lex/${project}-bot`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: RemovalPolicy.DESTROY,
    });
    const role = new iam.Role(this, 'BotRole', {
      assumedBy: new iam.ServicePrincipal('lexv2.amazonaws.com'),
      description: 'Role for the Lex V2 reservation bot',
    });
    role.addToPolicy(new iam.PolicyStatement({ actions: ['polly:SynthesizeSpeech'], resources: ['*'] }));
    conversationLogs.grantWrite(role);

    // ------------------------------------------------------------
    // ⑥-b インテントとスロット（日本語）
    // ------------------------------------------------------------
    const codeHooks = {
      dialogCodeHook: { enabled: true }, // スロットを聞くたびに Lambda で確かめる（予約番号があるか、など）
      fulfillmentCodeHook: { enabled: true }, // 最後に Lambda で DynamoDB を照会・更新する
    };
    const reservationNumberSlot: lex.CfnBot.SlotProperty = {
      name: 'ReservationNumber',
      description: '4 桁の予約番号',
      slotTypeName: 'AMAZON.Number',
      valueElicitationSetting: {
        slotConstraint: 'Required',
        promptSpecification: prompt('4 桁の予約番号をお願いします。'),
        sampleUtterances: utterances('{ReservationNumber}', '予約番号は{ReservationNumber}です', '{ReservationNumber}番です'),
      },
    };

    const intents: lex.CfnBot.IntentProperty[] = [
      {
        // 予約の確認：予約番号を聞き、Lambda が DynamoDB から読んで答える
        name: 'CheckReservation',
        description: '予約の確認',
        sampleUtterances: utterances(
          '予約の確認',
          '予約を確認したい',
          '予約を確認したいです',
          '予約できているか知りたい',
          '予約の内容を教えてください',
          '予約番号{ReservationNumber}の確認',
          '予約番号は{ReservationNumber}です',
        ),
        slots: [reservationNumberSlot],
        slotPriorities: [{ priority: 1, slotName: 'ReservationNumber' }],
        ...codeHooks,
      },
      {
        // 予約の変更：予約番号・新しい日付・人数を聞き、確認してから Lambda が更新する
        name: 'ChangeReservation',
        description: '予約の変更（日付・人数）',
        sampleUtterances: utterances(
          '予約の変更',
          '予約を変更したい',
          '予約の日にちを変えたい',
          '人数を変えたい',
          '人数を変更したいです',
          '予約を{NewDate}に変更したい',
          '{PartySize}人に変更したい',
        ),
        slots: [
          reservationNumberSlot,
          {
            name: 'NewDate',
            description: '変更後の日付',
            slotTypeName: 'AMAZON.Date',
            valueElicitationSetting: {
              slotConstraint: 'Required',
              promptSpecification: prompt('変更後の日付をお願いします。例えば、来週の金曜日、のようにお話しください。'),
              sampleUtterances: utterances('{NewDate}', '{NewDate}にしたい', '{NewDate}でお願いします'),
            },
          },
          {
            name: 'PartySize',
            description: '人数',
            slotTypeName: 'AMAZON.Number',
            valueElicitationSetting: {
              slotConstraint: 'Required',
              promptSpecification: prompt('人数は何名様ですか？'),
              sampleUtterances: utterances('{PartySize}', '{PartySize}人', '{PartySize}名です', '{PartySize}人でお願いします'),
            },
          },
        ],
        slotPriorities: [
          { priority: 1, slotName: 'ReservationNumber' },
          { priority: 2, slotName: 'NewDate' },
          { priority: 3, slotName: 'PartySize' },
        ],
        // 確認プロンプト：「はい」なら更新、「いいえ」なら取りやめ
        intentConfirmationSetting: {
          promptSpecification: prompt(
            '予約番号{ReservationNumber}のご予約を、{NewDate}、{PartySize}名様に変更します。よろしいですか？',
          ),
          declinationResponse: { messageGroupsList: [say('かしこまりました。変更は取りやめます。')], allowInterrupt: true },
        },
        ...codeHooks,
      },
      {
        // 営業時間：Lambda が店の情報を答える（スロットなし）
        name: 'BusinessHours',
        description: '営業時間・定休日の案内',
        sampleUtterances: utterances(
          '営業時間',
          '営業時間を教えて',
          '何時まで開いていますか',
          '何時から開いていますか',
          '定休日はいつですか',
          '今日は営業していますか',
          'ランチは何時までですか',
        ),
        fulfillmentCodeHook: { enabled: true },
      },
      {
        // オペレーターにつなぐ：フローがこのインテント名を見てキューに転送する
        name: 'TalkToAgent',
        description: 'オペレーターと話したい',
        sampleUtterances: utterances(
          'オペレーター',
          'オペレーターと話したい',
          'オペレーターにつないでください',
          '人と話したい',
          'スタッフと話したい',
          '担当の方をお願いします',
          'キャンセルしたい',
          '予約をキャンセルしたい',
          '新しく予約したい',
        ),
        fulfillmentCodeHook: { enabled: true },
      },
      {
        // 用件がもうない：フローが「ありがとうございました」と言って終える
        name: 'Goodbye',
        description: 'ほかに用件はない',
        sampleUtterances: utterances('以上です', 'ありません', '大丈夫です', 'いいえ', 'もうないです', 'それだけです', '終わります'),
      },
      {
        // フォールバック：どのインテントにも当てはまらないとき（必須）
        name: 'FallbackIntent',
        description: 'どのインテントにも当てはまらない',
        parentIntentSignature: 'AMAZON.FallbackIntent',
        fulfillmentCodeHook: { enabled: true },
      },
    ];

    const locale: lex.CfnBot.BotLocaleProperty = {
      localeId: 'ja_JP',
      description: '日本語',
      nluConfidenceThreshold: 0.4, // これより自信が低いと FallbackIntent になる
      voiceSettings: { voiceId: props.voiceId, engine: 'neural' },
      intents,
    };

    this.bot = new lex.CfnBot(this, 'Bot', {
      name: `${project}-bot`,
      description: 'Reservation bot for the fictional restaurant Hoshimame-tei',
      roleArn: role.roleArn,
      dataPrivacy: { ChildDirected: false },
      idleSessionTtlInSeconds: 300,
      autoBuildBotLocales: true, // ★ デプロイのときにロケールをビルドする
      botLocales: [locale],
    });

    // ------------------------------------------------------------
    // ⑦ バージョンとエイリアス（Connect は DRAFT ではなく、エイリアスを呼ぶ）
    // ------------------------------------------------------------
    // ボットの定義が変わったときだけ新しいバージョンができるよう、定義のハッシュを ID に含める
    const hash = crypto.createHash('sha256').update(JSON.stringify(locale)).digest('hex').slice(0, 8);
    const version = new lex.CfnBotVersion(this, `BotVersion${hash}`, {
      botId: this.bot.attrId,
      description: `definition ${hash}`,
      botVersionLocaleSpecification: [{ localeId: 'ja_JP', botVersionLocaleDetails: { sourceBotVersion: 'DRAFT' } }],
    });

    this.alias = new lex.CfnBotAlias(this, 'BotAlias', {
      botId: this.bot.attrId,
      botAliasName: 'live',
      botVersion: version.attrBotVersion,
      description: 'Alias used by the Amazon Connect flow',
      botAliasLocaleSettings: [
        {
          localeId: 'ja_JP',
          botAliasLocaleSetting: {
            enabled: true,
            codeHookSpecification: {
              lambdaCodeHook: { lambdaArn: props.hookFn.functionArn, codeHookInterfaceVersion: '1.0' },
            },
          },
        },
      ],
      conversationLogSettings: {
        textLogSettings: [
          {
            enabled: true,
            destination: { cloudWatch: { cloudWatchLogGroupArn: conversationLogs.logGroupArn, logPrefix: 'live/' } },
          },
        ],
      },
    });
    this.aliasArn = `arn:${Aws.PARTITION}:lex:${Aws.REGION}:${Aws.ACCOUNT_ID}:bot-alias/${this.bot.attrId}/${this.alias.attrBotAliasId}`;

    // Lex（このエイリアスだけ）が Lambda を呼べるようにする
    props.hookFn.addPermission('InvokeFromLex', {
      principal: new iam.ServicePrincipal('lexv2.amazonaws.com'),
      action: 'lambda:InvokeFunction',
      sourceArn: this.aliasArn,
      sourceAccount: Stack.of(this).account,
    });
  }
}
