# リレー時間割 AWS版

## 構成
- GitHub + AWS Amplify Hosting：Web画面の公開と自動デプロイ
- API Gateway + Lambda：APIと自動割り当て処理
- DynamoDB：参加者・希望・時間割の保存

## 仕様
2027年1月16日9:00〜1月17日21:00（日本時間）、30分刻み72枠、1人1回。希望状況と時間割は全員に公開。自動割り当て後、主催者が手動修正できます。

## 重要
この初期版は小規模イベント向けです。参加者の名前と希望枠は公開されます。誰でも回答を送信できるため、いたずら対策（CAPTCHA・レート制限）は本番前に検討してください。主催者キーはGitHubやHTMLに書かず、AWSのCloudFormationパラメータにのみ設定してください。AWS利用料が発生する場合があります。AWS Budgetsで予算アラートを設定してください。

## 1. GitHubへアップロード
`index.html`、`amplify.yml`、`backend`フォルダ、`README.md`を `Denochan121/relay-timetable` の直下にアップロードします。

## 2. AWSバックエンドをデプロイ
AWSコンソールのリージョンを東京（ap-northeast-1）にします。CloudShellを開き、GitHubリポジトリをcloneして次を実行します。

```bash
git clone https://github.com/Denochan121/relay-timetable.git
cd relay-timetable/backend
sam build
sam deploy --guided
```

初回の質問ではStack Nameを`relay-timetable`、Regionを`ap-northeast-1`にします。AdminKeyには20文字以上のランダムな秘密文字列を入力し、安全に保管してください。SAMがIAMロール作成を求めたら許可します。完了後、Outputsの`ApiBaseUrl`を控えます。

## 3. API URLを画面に設定
GitHubで`index.html`を編集し、先頭付近の
`const API='PASTE_API_GATEWAY_URL_HERE'`
をOutputsの`ApiBaseUrl`に置き換えてコミットします。末尾に`/`は付けません。

## 4. Amplifyで公開
https://console.aws.amazon.com/amplify/ を開き、New app → Host web app → GitHub → `Denochan121/relay-timetable` → `main`を選択してデプロイします。ルートにある`amplify.yml`を使用して静的公開します。以降、GitHubのmainブランチへの変更はAmplifyに自動反映されます。

## 5. 動作確認
テスト参加者を登録し、希望状況を確認。主催者タブにAdminKeyを入力して自動作成し、完成時間割を確認します。テスト後はDynamoDBコンソールからテスト項目を削除してください。

## 日程変更
日程を変更する場合は`index.html`のSTART日付と、Lambdaの72枠制限（0〜71）を両方変更してください。
