/**
 * ⑨ 問い合わせフローを「Flow language」（JSON）で組み立てる
 *
 * 1 つのブロック（Action）は Identifier・Type・Parameters・Transitions を持つ。
 * Transitions の NextAction が次のブロック、Conditions が分岐、Errors がエラーのときの行き先。
 * 管理画面のフローデザイナーで開くと、同じものがブロックの図として表示される（04 章）。
 */

type Action = {
  Identifier: string;
  Type: string;
  Parameters: Record<string, unknown>;
  Transitions: {
    NextAction?: string;
    Conditions?: { NextAction: string; Condition: { Operator: string; Operands: string[] } }[];
    Errors?: { NextAction: string; ErrorType: string }[];
  };
};

const equals = (value: string, next: string) => ({
  NextAction: next,
  Condition: { Operator: 'Equals', Operands: [value] },
});
const onError = (next: string, ...types: string[]) => types.map((ErrorType) => ({ NextAction: next, ErrorType }));

/** 管理画面で開いたときにブロックが重ならないよう、左から順に並べる位置を付ける */
function withLayout(actions: Action[], start: string) {
  const ActionMetadata: Record<string, unknown> = {};
  actions.forEach((a, i) => {
    ActionMetadata[a.Identifier] = { position: { x: 220 + (i % 6) * 260, y: 40 + Math.floor(i / 6) * 260 } };
  });
  return {
    Version: '2019-10-30',
    StartAction: start,
    Metadata: { entryPointPosition: { x: 40, y: 40 }, ActionMetadata },
    Actions: actions,
  };
}

export interface InboundFlowProps {
  readonly shopName: string;
  readonly voiceId: string;
  readonly botAliasArn: string;
  readonly noticeFnArn: string;
  readonly hoursArn: string;
  readonly queueArn: string;
  readonly whisperFlowArn: string;
  readonly operatorHoursText: string;
}

/** ⑨-a 着信（入口）のフロー：声と言語 → 録音と分析 → お知らせ → ボット → 必要なときだけオペレーター */
export function inboundFlow(p: InboundFlowProps) {
  // ボットの結果（インテント名）ごとの行き先。1 回目と 2 回目（ほかにご用件は？）で共通
  const intentConditions = [
    equals('CheckReservation', 'check-escalate'),
    equals('ChangeReservation', 'check-escalate'),
    equals('BusinessHours', 'anything-else'),
    equals('TalkToAgent', 'set-attributes'),
    equals('Goodbye', 'goodbye'),
    equals('FallbackIntent', 'set-attributes'),
  ];
  const lexErrors = [
    ...onError('set-attributes', 'NoMatchingCondition', 'NoMatchingError'),
    ...onError('goodbye', 'InputTimeLimitExceeded'),
  ];
  const lexBot = (id: string, text: string): Action => ({
    Identifier: id,
    Type: 'ConnectParticipantWithLexBot',
    Parameters: {
      Text: text,
      LexV2Bot: { AliasArn: p.botAliasArn },
      LexSessionAttributes: { channel: '$.Channel' }, // ボット（Lambda）にチャネル（VOICE / CHAT）を渡す
    },
    Transitions: { NextAction: 'set-attributes', Conditions: intentConditions, Errors: lexErrors },
  });
  const message = (id: string, text: string, next: string): Action => ({
    Identifier: id,
    Type: 'MessageParticipant',
    Parameters: { Text: text },
    Transitions: { NextAction: next, Errors: onError(next, 'NoMatchingError') },
  });

  const actions: Action[] = [
    // (1) フローのログを CloudWatch Logs に出す
    {
      Identifier: 'enable-logging',
      Type: 'UpdateFlowLoggingBehavior',
      Parameters: { FlowLoggingBehavior: 'Enabled' },
      Transitions: { NextAction: 'set-voice' },
    },
    // (2) 声（Polly の日本語のニューラル音声）
    {
      Identifier: 'set-voice',
      Type: 'UpdateContactTextToSpeechVoice',
      Parameters: { TextToSpeechVoice: p.voiceId, TextToSpeechEngine: 'Neural' },
      Transitions: { NextAction: 'set-language', Errors: onError('set-language', 'NoMatchingError') },
    },
    // (3) 問い合わせの言語。Lex V2 のロケール（ja_JP）と合っていないとボットが動かない
    {
      Identifier: 'set-language',
      Type: 'UpdateContactData',
      Parameters: { LanguageCode: 'ja-JP', TargetContact: 'Current' },
      Transitions: { NextAction: 'set-whisper', Errors: onError('set-whisper', 'NoMatchingError') },
    },
    // (4) オペレーターが応答したときに流す「ささやき（whisper）」のフロー
    {
      Identifier: 'set-whisper',
      Type: 'UpdateContactEventHooks',
      Parameters: { EventHooks: { AgentWhisper: p.whisperFlowArn } },
      Transitions: { NextAction: 'recording-voice', Errors: onError('recording-voice', 'NoMatchingError') },
    },
    // (5) 通話の録音と Contact Lens の分析（音声）。チャットなら ChannelMismatch で (6) へ
    {
      Identifier: 'recording-voice',
      Type: 'UpdateContactRecordingAndAnalyticsBehavior',
      Parameters: {
        VoiceBehavior: {
          VoiceRecordingBehavior: { RecordedParticipants: ['Agent', 'Customer'], IVRRecordingBehavior: 'Disabled' },
          VoiceAnalyticsBehavior: {
            Enabled: 'True',
            AnalyticsLanguage: 'ja-JP',
            AnalyticsModes: ['PostContact'], // 通話が終わってから分析する
            SentimentConfiguration: { Enabled: 'True' },
            // 日本語は機密情報のマスキング（Redaction）の対象外（07 章）
            ConversationalAnalyticsRedactionConfiguration: { Enabled: 'False' },
          },
        },
      },
      Transitions: {
        NextAction: 'get-notice',
        Errors: [...onError('recording-chat', 'ChannelMismatch'), ...onError('get-notice', 'NoMatchingError')],
      },
    },
    // (6) Contact Lens の分析（チャット）
    {
      Identifier: 'recording-chat',
      Type: 'UpdateContactRecordingAndAnalyticsBehavior',
      Parameters: {
        ChatBehavior: {
          ChatAnalyticsBehavior: {
            Enabled: 'True',
            AnalyticsLanguage: 'ja-JP',
            AnalyticsModes: ['ContactLens'],
            SentimentConfiguration: { Enabled: 'True' },
            ConversationalAnalyticsRedactionConfiguration: { Enabled: 'False' },
          },
        },
      },
      Transitions: {
        NextAction: 'get-notice',
        Errors: onError('get-notice', 'ChannelMismatch', 'NoMatchingError', 'InFlightRedactionConfigurationFailed'),
      },
    },
    // (7) Lambda で「店からのお知らせ」入りのあいさつを作る（結果は $.External.〇〇）
    {
      Identifier: 'get-notice',
      Type: 'InvokeLambdaFunction',
      Parameters: {
        LambdaFunctionARN: p.noticeFnArn,
        InvocationTimeLimitSeconds: '3',
        InvocationType: 'SYNCHRONOUS',
        ResponseValidation: { ResponseType: 'STRING_MAP' },
      },
      Transitions: { NextAction: 'greeting', Errors: onError('greeting-default', 'NoMatchingError') },
    },
    message('greeting', '$.External.greeting', 'ask-bot'),
    message('greeting-default', `お問い合わせありがとうございます。${p.shopName}です。`, 'ask-bot'),
    // (8) Lex のボットに用件を聞いてもらう。結果のインテント名で分かれる
    lexBot('ask-bot', 'ご用件をお話しください。予約の確認、予約の変更、営業時間のご案内をお受けできます。オペレーターと話したい場合は、オペレーター、とお話しください。'),
    // (9) 確認・変更のあと、Lambda が「人に任せたい」（escalate）としたらオペレーターへ
    {
      Identifier: 'check-escalate',
      Type: 'Compare',
      Parameters: { ComparisonValue: '$.Lex.SessionAttributes.escalate' },
      Transitions: {
        NextAction: 'anything-else',
        Conditions: [equals('true', 'set-attributes')],
        Errors: onError('anything-else', 'NoMatchingCondition'),
      },
    },
    lexBot('anything-else', 'ほかにご用件はありますか？ なければ、以上です、とお話しください。'),
    // (10) オペレーターに渡す情報を「問い合わせ属性」に保存する（ささやき・問い合わせの詳細で見える）
    {
      Identifier: 'set-attributes',
      Type: 'UpdateContactAttributes',
      Parameters: {
        Attributes: {
          intent: '$.Lex.IntentName',
          topic: '$.Lex.SessionAttributes.topic',
          reservationId: '$.Lex.SessionAttributes.reservationId',
          customerName: '$.Lex.SessionAttributes.customerName',
          reason: '$.Lex.SessionAttributes.reason',
        },
        TargetContact: 'Current',
      },
      Transitions: { NextAction: 'check-hours', Errors: onError('check-hours', 'NoMatchingError') },
    },
    // (11) オペレーターの受付時間か？
    {
      Identifier: 'check-hours',
      Type: 'CheckHoursOfOperation',
      Parameters: { HoursOfOperationId: p.hoursArn },
      Transitions: {
        NextAction: 'closed',
        Conditions: [equals('True', 'set-queue'), equals('False', 'closed')],
        Errors: onError('closed', 'NoMatchingError'),
      },
    },
    message('closed', `申し訳ございません。ただいまオペレーターの受付時間外です。受付時間は${p.operatorHoursText}です。`, 'disconnect'),
    // (12) キューを決めて、転送する
    {
      Identifier: 'set-queue',
      Type: 'UpdateContactTargetQueue',
      Parameters: { QueueId: p.queueArn },
      Transitions: { NextAction: 'to-agent', Errors: onError('error', 'NoMatchingError') },
    },
    message('to-agent', 'オペレーターにおつなぎします。少々お待ちください。', 'transfer'),
    {
      Identifier: 'transfer',
      Type: 'TransferContactToQueue',
      Parameters: {},
      Transitions: {
        NextAction: 'error',
        Errors: [...onError('busy', 'QueueAtCapacity'), ...onError('error', 'NoMatchingError')],
      },
    },
    message('busy', 'ただいま大変混み合っております。恐れ入りますが、時間をおいてお問い合わせください。', 'disconnect'),
    message('error', '申し訳ございません。システムの都合でおつなぎできませんでした。', 'disconnect'),
    message('goodbye', 'お問い合わせありがとうございました。失礼いたします。', 'disconnect'),
    { Identifier: 'disconnect', Type: 'DisconnectParticipant', Parameters: {}, Transitions: {} },
  ];
  return withLayout(actions, 'enable-logging');
}

/** ⑨-b オペレーターへの「ささやき」：応答した瞬間に、用件と予約番号をオペレーターだけに伝える */
export function agentWhisperFlow() {
  const actions: Action[] = [
    {
      Identifier: 'whisper',
      Type: 'MessageParticipant',
      Parameters: {
        Text: '用件は、$.Attributes.topic。予約番号は、$.Attributes.reservationId。お名前は、$.Attributes.customerName です。',
      },
      Transitions: { NextAction: 'end', Errors: onError('end', 'NoMatchingError') },
    },
    { Identifier: 'end', Type: 'EndFlowExecution', Parameters: {}, Transitions: {} },
  ];
  return withLayout(actions, 'whisper');
}
