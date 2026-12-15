# Ollama Model Browser

[English](README.md) | 日本語

[Ollamaのモデルライブラリ](https://ollama.com/library)を一覧・検索・絞り込み・並べ替えするTkinterアプリです。

## 注意

- このプロジェクトのコードはAIが生成しました。
- 今後、保守する予定はありません。

## 必要環境

- Python 3.10以上でTkinterが使えること
- モデル一覧の取得時にインターネット接続が必要

## 実行

```sh
python -m pip install -r requirements.txt
python ollama_model_browser.py
```

## ファイル構成

- `ollama_model_browser.py` — 画面とエントリポイント
- `catalog.py` — モデル一覧の取得・解析・検索・絞り込み・並べ替え
- `i18n.py` — 翻訳データの読み込みとOSロケールの判定
- `languages.json` — 言語別の翻訳データ

## ライセンス

MITライセンスです。詳細は[LICENSE](LICENSE)を参照してください。
