# sakura-bot2

`discord.py` で作られた、複数サーバー向けのDiscord Botです。スラッシュコマンドと `!skr_` 形式のプレフィックスコマンドに対応しています。

## 主な機能

- 発言数・VC時間の記録、レベルやランキング表示
- じゃんけん、クイズ、ダイス、おみくじ、ルーレット
- リマインダー、挨拶、自動計算
- サーバー管理、モデレーション、ロール付与パネル
- 地震速報の取得・通知
- 実績の解除通知、達成状況・ランキング表示

Cogは `cogs/` から起動時に自動で読み込まれます。DBを使うCogは、共有PostgreSQL接続を利用します。

## 必要なもの

- Python 3.10以降
- Discord BotアプリケーションとBotトークン
- PostgreSQLデータベース

依存パッケージは `requirements.txt` にあります。

## セットアップ（Windows）

1. Discord Developer PortalでアプリケーションとBotを作成し、Botトークンを用意します。
2. **Bot > Privileged Gateway Intents** で、次のIntentを有効にします。コードは `Intents.all()` を使用しています。
   - Presence Intent
   - Server Members Intent
   - Message Content Intent
3. OAuth2 URL Generatorで `bot` と `applications.commands` のスコープを選び、必要な権限を付けてBotをサーバーに招待します。必要な権限は有効にする機能に応じて設定してください。例: メッセージの表示・送信、埋め込みリンク、メッセージ履歴の閲覧、メッセージ管理、ロール管理、モデレーション。
4. プロジェクトのルートに `.env` を作り、設定を記入します。

```dotenv
DISCORD_TOKEN=DiscordのBotトークン
DATABASE_URL3=postgresql://ユーザー名:パスワード@ホスト:5432/データベース名

# 任意: Botオーナーとして扱うDiscordユーザーID（カンマまたは空白区切り）
OWNER_IDS=123456789012345678

# 任意: リマインダーのタイムゾーン。既定値はAsia/Tokyo
TZ_NAME=Asia/Tokyo

# 任意: じゃんけん専用DB。省略するとDATABASE_URL3を使用
# DATABASE_URL2=postgresql://ユーザー名:パスワード@ホスト:5432/データベース名
```

トークンやDBパスワードは共有・公開しないでください。`.env` をGitへコミットしないようにしてください。

5. PowerShellでプロジェクトのルートに移動し、仮想環境を作って依存パッケージを入れます。

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

6. 同じルートからBotを起動します。

```powershell
.\.venv\Scripts\python.exe main.py
```

`main.py` は起動時にCogを読み込み、スラッシュコマンドを同期します。DBのテーブルや設定用カラムも各Cogの起動時に作成・更新されます。ログはコンソールと `logs/bot.log` に出力されます。

## よく使うコマンド

| コマンド | 内容 |
| --- | --- |
| `/help` | コマンド一覧 |
| `/level`、`/rank` | 発言レベルとランキング |
| `/level_goal` | 指定した発言レベルまでの必要XPと発言数の目安 |
| `/vclevel`、`/vcrank` | VCレベルとランキング |
| `/vclevel_goal` | 指定したVCレベルまでの必要XPと通話時間の目安 |
| `/quiz`、`/janken play` | クイズ、じゃんけん |
| `/omikuji`、`/roulette` | おみくじ、メンバー抽選 |
| `/remind`、`/remind_weekly` | 1回または毎週のリマインダー |
| `/achievement` | 実績・音ゲータグの獲得状況を表示。カテゴリと達成状態を選択可能 |
| `/achievement_ranking` | 実績獲得数ランキング |
| `/achievement_role` | 実績数1位用ロールを作成・設定 |
| `/achievement_grant` | 管理者・Botオーナーが実績を補填付与 |
| `/achievement_sync_ranks` | 管理者・Botオーナーが既存のテキスト/VCランクを実績へ一括反映（実績機能ON時） |
| `/mod ...` | モデレーション操作 |
| `/setting ...` | サーバーごとの機能設定 |

プレフィックスコマンドは `!skr_` で始まります。例: `!skr_help`、`!skr_ping`。

発言、VC、実績、じゃんけんのランキングは上位10件を表示し、11位以下は「11位以下を表示」ボタンから実行者だけに見えるページで確認できます。

### 実績の設定

実績機能は既定でOFFです。サーバー管理者またはBotオーナーが設定できます。

- `/setting achievement enabled:true` — 実績を有効化
- `/setting achievement enabled:false` — 実績を無効化
- `/setting achievement channel:#チャンネル` — 解除通知先を設定
- `/setting achievement winner_role:@ロール` — 1位に付与する既存ロールを設定
- `/setting music_tags enabled:true` — 音ゲータグを有効化（初期状態はOFF）
- `/setting music_tags enabled:false` — 音ゲータグを無効化
- `/achievement_role` — 実績1位用ロールを1つ作成し、自動付与を有効化
- `/achievement_grant` — 管理者またはBotオーナーが実績候補とメンバーのメンション/IDを指定。複数人へ一括補填すると通知Embedに全員の名前と「(補填)」をまとめて表示
- `/achievement` — カテゴリを「通常」または「音ゲー関連実績」から選択。サーバー全体または指定メンバーの達成状況を絞り込み表示
- `/achievement member:@メンバー` — 指定メンバーの獲得状況を表示

解除通知には実績名、条件、サーバー内の何人目か、取得率が表示されます。実績データはサーバーごとにPostgreSQLへ保存されます。

テキストランク（Bronze〜God）とVCランク（Active Speaker〜Voice Master）への昇格で、それぞれ対応する実績を解除します。実績機能を有効にすると以降の昇格を自動判定します。既存ランクも反映する場合は、実績機能をONにしてから `/achievement_sync_ranks` を実行してください。一括反映時は実績ごとに達成者をまとめて設定チャンネルへ通知し、実績一覧とランキングにも記録します。

音ゲータグはサーバーごとにON/OFFでき、初期状態はOFFです。管理者またはBotオーナーが `/setting music_tags enabled:true` で有効化します。獲得通知には実績と同じチャンネル（`/setting achievement channel`）を使い、`/achievement` のカテゴリから獲得状況を確認できます。

音ゲータグには「さいたま2000」を含む発言で獲得する「今日のご飯は？」と、指定された2曲のペアを同じ発言に含める（一般的な略称も対応）「やっぱxi・削除なんだよね」を追加しています。

## 構成

```text
main.py          起動、イベント、ログ、Cog自動読み込み
cogs/            Bot機能ごとのCog
utils/db.py      共有PostgreSQL接続プール
utils/perms.py   管理者・オーナー権限チェック
requirements.txt Python依存パッケージ
```
