[日本語](#日本語)

# Universal Character Sheet Designer

![The ComfyUI editor with the four-sided turnaround selected, resolution controls and the complete layout preview](docs/interface-en.png)

## English

Turn one character image into a multi-view reference sheet in ComfyUI. Pick from 14 views, preview the layout, then either render natively with Ideogram 4.6 or export a backend-independent plan for SDXL, Flux, Qwen, Ideogram, or an external pipeline. You can also make a sheet of six facial expressions.

[Example Ideogram workflow](<example_workflows/Ideogram 4.6 Character Sheet Designer.json>) · [Use with any model](#use-with-any-model) · [Generation times](#generation-times)

### Install

1. Install a current ComfyUI. The universal planner has no model requirement. For the native Ideogram renderer, use a ComfyUI build with **Ideogram4Scheduler** and the **ideogram4** CLIP type (tested with ComfyUI 0.48.0). No other custom nodes or extra Python packages are required.
2. Clone this repository into `ComfyUI/custom_nodes/`. Check that `ComfyUI-Ideogram-46-Character-Sheet-Designer/__init__.py` is directly inside that directory tree.

```sh
git clone https://github.com/theCosmicCrafter/ComfyUI-Ideogram-46-Character-Sheet-Designer.git
```

3. Only for native Ideogram rendering, get the [Ideogram 4.6 dev ComfyUI weights](https://huggingface.co/ideogram-ai/Ideogram-4.6-dev-Comfy) separately. The example uses these files under `ComfyUI/`. Select the corresponding files in the loaders if your paths differ.

| Loader | Example file | Folder |
|---|---|---|
| Load Diffusion Model | `ideogram_4.6_int8_convrot.safetensors` | `models/diffusion_models/ideogram/` |
| Load CLIP · `ideogram4` | `qwen3vl_8b_int8_convrot.safetensors` | `models/text_encoders/` |
| Load VAE | `flux2-vae.safetensors` | `models/vae/` |

4. Restart ComfyUI and refresh the browser. For native Ideogram rendering, drag the [example workflow](<example_workflows/Ideogram 4.6 Character Sheet Designer.json>) onto the canvas or search for **Ideogram 4.6 Character Sheet Designer** under **image → Ideogram 4.6**. For other backends, search for **Universal Character Sheet Planner** under **image → Character Sheet**.

### Make your first Ideogram sheet

1. In **Load Image**, replace the placeholder with a clear front view of one character. Connect it to `character_image`. The three optional reference inputs can supply other angles or details.
2. Start with **Standard · 5 views**, **Auto**, **Instruction JSON** and **12 steps**. The header shows the planned passes and whether the layout image will be sent to the model. The preview stays visible either way.
3. Run the workflow. The example saves a PNG. The node also returns the generated prompt, sheet width and height.

### Use with any model

**Universal Character Sheet Planner** is the model-independent entry point. It uses the same visual designer and layout compiler, but does not require `MODEL`, `CLIP`, `VAE`, steps, a scheduler, or Ideogram weights. Connect the primary reference to `character_image`; the node passes it through so you can keep image ordering explicit in the downstream backend graph.

| Output | Use |
|---|---|
| `guide_image` | Mannequin/layout guide for visual inspection, ControlNet-style conditioning, or external tools. |
| `panel_mask` | White panel regions on black for masking, inpainting or compositing experiments. |
| `prompt` | All job prompts joined together; directly useful when the plan resolves to one job. |
| `manifest_json` | Stable JSON plan with canvas size, panel bounds, reference order, render regions and per-job prompts. |
| `width` / `height` | Final sheet dimensions. |
| `job_count` | Number of independent render jobs selected by Single pass, Grouped, Individual or Auto. |
| `character_image` | Pass-through of the primary reference. |

Add **Universal Character Sheet Job** for each pass you want to render. Connect `manifest_json`, choose `job_index`, and use its prompt, sheet-region coordinates and sampling dimensions in your own SDXL/Flux/Qwen/Ideogram graph. The manifest's `reference_plan` defines the meaning of `image 1`, `image 2`, and so on; keep the same order when wiring reference images into the backend.

Use **Natural language** for the most portable prompt. The JSON formats preserve the structured editing instruction schema for backends that understand similar instructions, but they are not a universal prompt standard. A typical graph is: planner `manifest_json` → one or more Job nodes; Job `prompt` → the backend's positive text encoder; Job `sample_width` / `sample_height` → its latent/image size inputs; Job `x` / `y` and region dimensions → cropping or compositing nodes. For a single-pass sheet, the combined `prompt` and full-sheet `width` / `height` are usually enough.

This makes layout and prompt planning portable. It does not invent character consistency: that still depends on the backend's reference, IP-Adapter, LoRA, ControlNet or editing capability. For Ideogram 4.6, the original node remains the simplest end-to-end path because it expands into the native sampling graph automatically.

### Full-body views and asymmetry

Choose **Turnaround · 4 sides** for front, right-facing, left-facing and back views. **Left-facing side** shows the character’s left side. The model draws each side from the reference. Check one-sided details before using the result.

For the most consistent proportions, use a front view that includes the feet and leave a little space around the silhouette. To add portraits to the four-sided sheet, select **Portrait** and **Right-facing profile**. Auto renders the portraits and full figures separately. Older workflows keep their selected views, but Auto may now produce a different result at the same seed.

**View direction** describes where the character faces on screen. In **Prompts → Features and asymmetry**, left and right belong to the character. For example, enter “gold” on their left and “blue” on their right for the iris color. In a front view, gold appears on the viewer’s right. Use the same fields for bangs, markings, ears, clothing or a tail. Leave unused fields empty.

| Control | When to use it |
|---|---|
| Auto | Separates portraits and full figures to preserve their proportions. With Follow generation, sheets with full figures use no layout image. If a group exceeds the model size limit, Auto renders the whole sheet in one pass. |
| Single pass / Grouped / Individual | Render the whole sheet, split it by subject area, or render each view separately. The node assembles the results. |
| Layout control → Manual | Switch the layout image on or off independently. Keep the seed fixed to compare. The main character image is always required. |
| Resolution | Start with Standard. Choose 2K or 4K for a fixed long edge. Higher pixel counts may require more VRAM. |
| Language | Auto follows ComfyUI. English and Japanese can also be selected manually. |

The preview is a guide. Check both profiles, the three-quarter views and the back for misplaced details. If a panel is difficult, try **Individual** or a view-specific prompt. **BBOX JSON** is experimental. For a caption over 2,048 tokens, shorten the instructions or split the sheet.

### Generation times

| Sheet | Output | Mode | Seconds per sheet | Runs |
|---|---|---|---:|---:|
| Four sides · Standard | 2528 × 1280 | Single pass | 37.9–39.3 | 2 |
| Four sides · 2K | 2048 × 1024 | Single pass | 32.4 | 1 |
| Four sides · 4K | 4096 × 2080 | Single pass | 140.9 | 1 |
| Six head angles | 1344 × 1280 | Single pass | 21.8 median (20.5–27.4) | 10 |
| Five views · 2K | 2048 × 832 | Grouped | 25.5–25.8 | 2 |
| Five views · Standard (earlier version) | 3168 × 1280 | Single pass | 56.2 | 1 |
| Five views · 4K | 4096 × 1664 | Grouped | 93.8 | 1 |

RTX 5060 Ti 16 GB · ComfyUI 0.48.0 · PyTorch 2.14.1+cu130 · INT8 models above · 12 steps · Instruction JSON · 1 MP reference cap · layout image off.

Times cover ComfyUI execution through WebP saving at quality 70 with the models already loaded. Queue time and initial loading are excluded. The four-sided tests used one full-body reference with Auto. Standard five-view sheets now use Grouped in Auto. The head tests used two characters and multiple seeds with the release prompts in an expanded graph. Five-view figures are from earlier development runs. Cache reuse, hardware and settings affect timing.

### Updates and licensing

For Git installs, run `git pull --ff-only` inside the node folder. Keep one copy, restart ComfyUI and refresh the page.

This fork extends the original [ukr8b3g-cmyk Ideogram 4.6 designer](https://github.com/ukr8b3g-cmyk/ComfyUI-Ideogram-46-Character-Sheet-Designer) with backend-independent planning. See [LICENSE](LICENSE) and [NOTICE](NOTICE.md) for the code and artwork. Review the [model terms](https://huggingface.co/ideogram-ai/Ideogram-4.6-dev-Comfy#license) separately.

## 日本語

[English](#english) · [Ideogram用サンプルワークフロー](<example_workflows/Ideogram 4.6 Character Sheet Designer.json>) · [任意のモデルで使う](#任意のモデルで使う) · [生成時間](#生成時間)

![全身四面図を選択した日本語版の画面。ビュー選択、解像度設定、配置プレビューの全体](docs/interface-ja.png)

キャラクター画像を1枚読み込み、14種類のビューから必要な向きを選ぶと、ComfyUIで1枚の設定画にまとめられます。Ideogram 4.6で直接生成できるほか、SDXL、Flux、Qwen、外部パイプラインなどに渡せるモデル非依存の配置・プロンプト計画も出力できます。正面の表情を6種類並べた表情集も作れます。

### インストール

1. 現在のComfyUIを用意します。Universal planner単体にモデル要件はありません。Ideogramレンダラーを使う場合は、**Ideogram4Scheduler** とCLIPの種類 **ideogram4** に対応したComfyUIが必要です（ComfyUI 0.48.0で確認）。他のカスタムノードや追加のPythonパッケージは不要です。
2. このリポジトリを `ComfyUI/custom_nodes/` にクローンします。`custom_nodes/ComfyUI-Ideogram-46-Character-Sheet-Designer/__init__.py` の位置にファイルがあれば準備完了です。

```sh
git clone https://github.com/theCosmicCrafter/ComfyUI-Ideogram-46-Character-Sheet-Designer.git
```

3. Ideogramで直接生成する場合のみ、[Ideogram 4.6 dev のComfyUI用モデル](https://huggingface.co/ideogram-ai/Ideogram-4.6-dev-Comfy)を別途用意します。サンプルで使うファイルと、`ComfyUI/` からの配置先は次のとおりです。保存場所が違う場合は各ローダーで選び直してください。

| ローダー | ファイル例 | 配置先 |
|---|---|---|
| Load Diffusion Model | `ideogram_4.6_int8_convrot.safetensors` | `models/diffusion_models/ideogram/` |
| Load CLIP · `ideogram4` | `qwen3vl_8b_int8_convrot.safetensors` | `models/text_encoders/` |
| Load VAE | `flux2-vae.safetensors` | `models/vae/` |

4. ComfyUIを再起動してブラウザーを再読み込みします。Ideogramで直接生成する場合は[サンプルワークフロー](<example_workflows/Ideogram 4.6 Character Sheet Designer.json>)をキャンバスにドロップするか、**image → Ideogram 4.6** から **Ideogram 4.6 Character Sheet Designer** を追加します。他のバックエンドでは **image → Character Sheet** から **Universal Character Sheet Planner** を追加します。

### Ideogramで最初の1枚を作る

1. 「画像を読み込む」で、キャラクター1体が正面を向いた鮮明な画像を選び、「キャラクター画像」に接続します。別角度や細部を補う参照画像を、さらに3枚まで追加できます。
2. まずは **標準5ビュー・生成方式 Auto・Instruction JSON・12ステップ** で試します。画面上部に生成回数と配置画像の有無が表示されます。配置画像を使わない場合もプレビューで構図を確認できます。
3. 実行するとサンプルではPNGが保存されます。ノードからは画像に加えて、生成に使ったプロンプトと画像の幅・高さも取り出せます。

### 任意のモデルで使う

**Universal Character Sheet Planner** はモデルに依存しない入口です。同じビジュアルエディターと配置計算を使いますが、`MODEL`、`CLIP`、`VAE`、ステップ数、スケジューラー、Ideogramの重みは不要です。メイン参照を `character_image` に接続すると、その画像は出力にもそのまま返るため、下流のバックエンドで画像順序を保ちやすくなります。

| 出力 | 用途 |
|---|---|
| `guide_image` | マネキン配置ガイド。確認、ControlNet系の補助、外部ツールに使えます。 |
| `panel_mask` | 黒地に白いパネル領域。マスク、インペイント、合成の実験用です。 |
| `prompt` | 全ジョブのプロンプトを連結したもの。1ジョブに解決される場合はそのまま使えます。 |
| `manifest_json` | canvasサイズ、パネル境界、参照順、生成領域、ジョブ別プロンプトを含む安定したJSON計画です。 |
| `width` / `height` | 最終シートの寸法です。 |
| `job_count` | Single pass、Grouped、Individual、Autoで選ばれた独立生成ジョブ数です。 |
| `character_image` | メイン参照画像のパススルーです。 |

生成したいパスごとに **Universal Character Sheet Job** を追加し、`manifest_json` を接続して `job_index` を選びます。プロンプト、シート内座標、サンプリング寸法をSDXL/Flux/Qwen/Ideogramなどのグラフで使えます。`reference_plan` が `image 1`、`image 2` の意味を決めるので、バックエンドへ参照画像を接続する順序も同じにしてください。

最も移植性が高いのは **Natural language** です。JSON形式は構造化された編集指示を保持しますが、すべてのバックエンドで共通するプロンプト規格ではありません。基本的なグラフは、planner の `manifest_json` → 必要数の Job ノード、Job の `prompt` → バックエンドの positive text encoder、Job の `sample_width` / `sample_height` → latent/image サイズ入力、Job の `x` / `y` と領域寸法 → crop/composite ノードという構成です。Single pass なら、連結済みの `prompt` とシート全体の `width` / `height` だけで足りることが多いです。

このノードが移植するのは配置とプロンプト計画です。キャラクター一貫性そのものは、バックエンド側の参照入力、IP-Adapter、LoRA、ControlNet、編集機能に依存します。Ideogram 4.6では、従来のノードがネイティブのサンプリンググラフへ自動展開するため、最も簡単な end-to-end の経路です。

### 全身の向きと左右差

**全身四面図（左右）** では、正面・右向き・左向き・背面を並べます。**左向き全身** では本人の左側が見えます。左右とも参照画像から生成するため、片側だけの装飾などは出力後に確認してください。

体型を保つには、足先まで写った正面画像を使い、輪郭の周りに少し余白を残してください。四面図に顔も加えるには「顔・胸」と「右向き横顔」を選びます。Autoでは顔と全身を別々に生成します。既存のワークフローでも選択したビューは維持されますが、Autoの変更により同じシードでも生成結果が変わることがあります。

**ビュー名の左右**は画面上で向く方向です。**「プロンプト」→「特徴と左右差」** にはキャラクター本人の左右を入力します。例えば瞳の色を左に「金色」、右に「青色」と指定すると、正面では画面右が金色になるよう指示します。前髪、模様、耳、衣装、尻尾にも使えます。指定しない欄は空欄で構いません。

| 設定 | 使い分け |
|---|---|
| Auto | 顔と全身を一緒に選ぶと、頭身を保ちやすいように別々に生成します。分割後の画像がモデルの上限を超える場合は一括生成に切り替えます。「Follow generation」では全身を含む場合に配置画像を使いません。 |
| Single pass / Grouped / Individual | 全体を一括、頭部や全身などのグループ別、1ビューずつの順です。分割した結果も1枚にまとめます。 |
| 配置画像の制御 → Manual | 配置画像の有無を手動で切り替えます。同じシードで比較できます。キャラクター画像は常に必要です。 |
| 解像度 | まずは「標準」を使い、長辺を指定したい場合は2Kか4Kを選びます。画素数が増えると必要なVRAMも増える場合があります。 |
| パネルの言語 | Auto はComfyUIの言語に従います。英語・日本語の手動指定もできます。 |

プレビューは配置の目安です。特に左右の横顔、斜め45度の前髪や瞳、背面の装飾を確認してください。難しい角度は **Individual** やビューごとの指示を試してください。**BBOX JSON** は実験機能です。指示が2,048トークンを超えた場合は文章を短くするか、生成を分割してください。

### 生成時間

| シート | 出力サイズ | 生成方式 | 1枚の所要時間 | 計測回数 |
|---|---|---|---:|---:|
| 全身四面図・標準 | 2528 × 1280 | 一括 | 37.9〜39.3秒 | 2回 |
| 全身四面図・長辺2K | 2048 × 1024 | 一括 | 32.4秒 | 1回 |
| 全身四面図・長辺4K | 4096 × 2080 | 一括 | 140.9秒 | 1回 |
| 頭部6方向 | 1344 × 1280 | 一括 | 中央値21.8秒（20.5〜27.4秒） | 10回 |
| 5ビュー・長辺2K | 2048 × 832 | グループ別 | 25.5〜25.8秒 | 2回 |
| 5ビュー・標準（旧版） | 3168 × 1280 | 一括 | 56.2秒 | 1回 |
| 5ビュー・長辺4K | 4096 × 1664 | グループ別 | 93.8秒 | 1回 |

RTX 5060 Ti 16 GB、ComfyUI 0.48.0、PyTorch 2.14.1+cu130、上記のINT8モデル、12ステップ、Instruction JSON、参照画像の上限1 MP、配置画像なしで計測しました。

モデル読み込み後、ComfyUIの実行開始からWebP品質70での保存完了までの時間です。キューの待ち時間と初回読み込みは含みません。全身四面図は全身の参照画像1枚とAutoで計測しました。現在の標準5ビューではAutoがグループ別生成を選びます。頭部はキャラクター2体と複数シードを使い、公開版と同じプロンプトで内部の処理を展開して計測しました。5ビューは開発中の実測です。キャッシュの再利用状況や環境、設定によって所要時間は変わります。

### 更新とライセンス

Gitで導入した場合はノードのフォルダーで `git pull --ff-only` を実行します。重複がないことを確認し、ComfyUIを再起動してページを再読み込みしてください。

このフォークは [ukr8b3g-cmyk の Ideogram 4.6 designer](https://github.com/ukr8b3g-cmyk/ComfyUI-Ideogram-46-Character-Sheet-Designer) にモデル非依存の計画機能を追加したものです。コードと画像の扱いは [LICENSE](LICENSE) と [NOTICE](NOTICE.md)、モデルの利用条件は[配布元の規約](https://huggingface.co/ideogram-ai/Ideogram-4.6-dev-Comfy#license)をご確認ください。
