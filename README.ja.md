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

[uv](https://docs.astral.sh/uv/)を使う場合:

```sh
uvx --from git+https://github.com/kona4395/ollama-model-browser ollama-model-browser
```

ローカルにクローンして実行する場合:

```sh
python -m pip install .
ollama-model-browser
```

## ファイル構成

- `pyproject.toml` — パッケージ設定と依存関係
- `src/ollama_model_browser/__init__.py` — パッケージマーカー
- `src/ollama_model_browser/__main__.py` — 画面とエントリポイント
- `src/ollama_model_browser/catalog.py` — モデル一覧の取得・解析・検索・絞り込み・並べ替え
- `src/ollama_model_browser/i18n.py` — 翻訳データの読み込みとOSロケールの判定
- `src/ollama_model_browser/languages.json` — 言語別の翻訳データ

## ライセンス

MITライセンスです。詳細は[LICENSE](LICENSE)を参照してください。
