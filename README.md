# pokeca-image — ポケカ画像取得(非公式)

ポケモンカードの型番とカード名から、日本語版のカード画像を [TCGdex](https://tcgdex.dev) で探すClaude用プラグインです。約13,700枚の索引を同梱し、型番の照合は通信なし、画像は1枚1回の通信で取得します。

## 使い方

たとえば次のように頼みます。

- 「SV2a 006/165 リザードンex の画像を用意して」
- 「201/165 のリザードンexは、どの弾のカード?」
- 「この在庫表の型番と名前から、コレクション帳用の画像をそろえて」

## 入れ方

- **Claude**: 「Add marketplace」が使えるときは、このリポジトリのURLを入れます。使えないときは `skills/pokeca-image` をZIPにして「Upload plugin」から追加します。
- **Claude Code**: `/plugin marketplace add yoichi-project01/pokeca-image` のあと `/plugin install pokeca-image@yoichi-pokeca`

claude.ai では、設定の「Capabilities」でコード実行をオンにし、許可ドメインに `assets.tcgdex.net` を追加してください(無料プランでは追加できません)。

## 対応範囲

主にサン&ムーン、ソード&シールド、スカーレット&バイオレット。旧裏〜PCG、プロモ、MEGAシリーズはTCGdexに画像がほとんどありません。BOXとパックには対応していません。

## データの送信とプライバシー

通信先は `assets.tcgdex.net` だけで、送るのはカードの弾コードと番号を含む画像URLだけです。個人情報は集めず、画像は利用者の作業フォルダにだけ保存します。

## 問い合わせ

不具合や権利に関する連絡は [Issues](https://github.com/yoichi-project01/pokeca-image/issues) へお願いします。

## 権利

株式会社ポケモン、任天堂、クリーチャーズ、ゲームフリーク、TCGdexとは関係のない非公式のツールです。カード画像は同梱していません。絵柄の権利は各権利者にあります。個人で使う範囲で利用し、公開や販売に使う場合は権利者の許可を確認してください。

コードはMITライセンスです。索引はTCGdexのデータベース(MIT)を加工したものです。
