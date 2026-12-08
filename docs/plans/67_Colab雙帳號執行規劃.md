# 67｜Colab 雙帳號執行規劃：帳號 A 算、帳號 B 存

> 適用：M5（T3 val）與 M6（T3 test）。
> 原則：**帳號 A 只負責運算，帳號 B 負責儲存**；共享範圍越小越好；GitHub 權杖只放在 Colab Secrets，不寫進 notebook。
> v2（12/8 23:40）：已與 repo 中的 `notebooks/colab_t3.md`（commit 23fbce2）對齊。兩者不一致時，以 notebook 為準。

---

## 0. 分工總表
| 項目 | 帳號 A（Colab Pro） | 帳號 B（教育版，400 GB） | 不放在 Google |
|---|---|---|---|
| 執行 Colab（L4 GPU） | ✅ | — | — |
| Qwen3-8B 權重（約 16 GB） | 每次開機時下載到 Colab 本機磁碟 `/content`，**不存 Drive** | — | HF 快取 |
| data/ 原始資料（您現有的資料夾） | ❌ **不共享給 A** | ✅ 擁有者 | — |
| 交換資料夾 `kg-gse-colab/`（bundle、結果） | 編輯者（透過共享與捷徑） | ✅ 擁有者 | — |
| repo | Colab 中 clone（GitHub 唯讀權杖） | — | GitHub（Private） |
| API 金鑰（B12） | ❌ | ❌ | 只在本機 `.env` |
| 結果回傳到本機 | — | Google 雲端硬碟電腦版同步，或在瀏覽器下載 | — |

**為什麼權重不存 Drive**：Colab 下載 HF 模型的速度通常每秒數百 MB，16 GB 大約 2–5 分鐘，比從 Drive 讀取還快，也不佔任何人的空間。

**為什麼不共享整個 data/**：Colab 只需要 bundle（已去識別、只含需要的案件與條文）。原始報告與完整資料留在帳號 B，降低外流風險（52、V-14）。

---

## 1. 帳號 B：建立交換資料夾並只共享它（約 5 分鐘）
1. **先檢查您現有的 data/ 資料夾連結**：右鍵 →「共用」→「一般存取權」必須是**「限制」**，不能是「知道連結的任何人」。
   您貼出的連結帶有 `usp=sharing`，請確認它沒有開放給所有人。
2. 在帳號 B 的「我的雲端硬碟」根目錄建立資料夾 **`kg-gse-colab`**，底下建立三個子資料夾：
   ```
   kg-gse-colab/
   ├── bundles/     ← 本機產生的 bundle_val.tar.gz（之後還有 bundle_test）放這裡
   ├── runs/        ← Colab 的輸出寫到這裡
   └── logs/        ← Colab 執行紀錄
   ```
3. 右鍵 `kg-gse-colab` →「共用」→ 加入**帳號 A 的 email**，權限選**「編輯者」**，取消勾選「通知」也可以。
   「一般存取權」維持「限制」。

## 2. 帳號 A：加入捷徑並檢查空間（約 3 分鐘）
1. 用帳號 A 開啟 Google 雲端硬碟 →「與我共用」→ 找到 `kg-gse-colab` → 右鍵 →「整理」→「新增捷徑」→ 選「我的雲端硬碟」。
   這樣在 Colab 掛載後，路徑會是 `/content/drive/MyDrive/kg-gse-colab`。
2. **空間判斷（重要）**：在別人擁有的資料夾中建立檔案時，檔案的擁有者是建立者，空間算在**建立者（帳號 A）**的額度。
   本研究的輸出（runs 與 logs）合計預估 **< 100 MB**。
   - 帳號 A 的剩餘空間 **≥ 300 MB** → 採**方案甲**（第 4 節直接寫入共享資料夾），最簡單。
   - 帳號 A 已滿（< 300 MB） → 採**方案乙**（第 5 節用 rclone 以帳號 B 的身分寫入），空間算在 B。
   查看方式：帳號 A 的雲端硬碟左下角「儲存空間」。

## 3. GitHub 與 Hugging Face 權杖（放在帳號 A 的 Colab Secrets）
1. **GitHub fine-grained token**（唯讀）：GitHub → Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token
   - Repository access：Only select repositories → `JoeyHuang329/kg-gse`
   - Permissions → Repository permissions → **Contents: Read-only**（其他一律不給）
   - Expiration：7 天（到 12/15 交件後自動失效）
2. **Hugging Face token**（Read）：huggingface.co → Settings → Access Tokens → New token（Read）。
3. 帳號 A 開啟 Colab →左側鑰匙圖示「Secrets」→ 新增 `GITHUB_TOKEN`、`HF_TOKEN`，並對 notebook 開啟「Notebook access」。
4. **repo 必須先改為 Private 並 push**（V-14），Colab 才 clone 得到 c172fef 之後的 commit。

## 4. 方案甲：Colab 指令（帳號 A 執行；結果直接寫到共享資料夾）
> 執行環境：Colab →「執行階段」→「變更執行階段類型」→ **L4 GPU**。每一格依序貼上執行。
> Colab Pro **不支援背景執行**：瀏覽器分頁要保持開啟，電腦不要休眠。斷線後，從格 1 重跑到格 5，再重跑格 6 即可續跑（run_t3 會從斷點續跑）。

**格 0：確認 GPU**
```python
!nvidia-smi --query-gpu=name,memory.total --format=csv
```

**格 1：掛載 Drive，確認共享資料夾**
```python
from google.colab import drive
drive.mount('/content/drive')
IO = '/content/drive/MyDrive/kg-gse-colab'
import os
assert os.path.isdir(IO), '找不到 kg-gse-colab：請確認帳號 A 已在「我的雲端硬碟」新增捷徑'
!ls -la "{IO}" "{IO}/bundles"
```

**格 2：讀取權杖、clone 指定 commit（權杖不會印出）**
```python
from google.colab import userdata
import os, subprocess
os.environ['HF_TOKEN'] = userdata.get('HF_TOKEN')
COMMIT = '23fbce2'   # val 用這個；test 必須改成 /lock-final t3 之後 Claude Code 指定的 commit
REPO = '/content/kg-gse'
if not os.path.isdir(REPO):
    gh = userdata.get('GITHUB_TOKEN')
    subprocess.run(['git', 'clone', '--quiet', f'https://x-access-token:{gh}@github.com/JoeyHuang329/kg-gse.git', REPO], check=True)
    subprocess.run(['git', '-C', REPO, 'remote', 'set-url', 'origin', 'https://github.com/JoeyHuang329/kg-gse.git'], check=True)
    del gh
subprocess.run(['git', '-C', REPO, 'fetch', '--quiet'], check=False)
subprocess.run(['git', '-C', REPO, 'checkout', '--quiet', COMMIT], check=True)
print(subprocess.run(['git', '-C', REPO, 'log', '-1', '--oneline'], capture_output=True, text=True).stdout)
```
> 第二次以後的 `fetch` 會因為 remote 已移除權杖而失敗；這是預期行為。要換 commit 時，請「中斷連線並刪除執行階段」後從格 0 重來。

**格 3：安裝（不覆蓋 Colab 內建的 torch）**
```python
%cd /content/kg-gse
!pip install -q -r requirements-colab.txt
!pip install -q --no-deps -e .
!python -c "import torch, transformers; print(torch.__version__, transformers.__version__, torch.cuda.get_device_name(0))"
```
> 預期印出 transformers **5.24.1**（requirements-colab.txt 固定 transformers、tokenizers、huggingface-hub 的版本）。若 pip 出現相依衝突的警告，把訊息貼回來。

**格 4：驗證 bundle 檔本身、解壓、驗證內容雜湊**
```python
BUNDLE = 'bundle_val.tar.gz'   # test 階段改為 bundle_test.tar.gz
!cd "{IO}/bundles" && sha256sum -c {BUNDLE}.sha256
!tar -xzf "{IO}/bundles/{BUNDLE}" -C /content/kg-gse/
!cd /content/kg-gse && sha256sum -c --quiet bundle_manifest/{BUNDLE.replace('.tar.gz','')}.SHA256SUMS && echo "bundle OK"
```
> bundles/ 中要同時放 `bundle_val.tar.gz` 與 `bundle_val.tar.gz.sha256` 兩個檔。

**格 5：下載 Qwen3-8B 到 Colab 本機磁碟的 HF 快取；把 runs、logs 連到共享資料夾**
```python
import os
os.environ['HF_HOME'] = '/content/hf'   # run_t3 依模型名稱載入，會讀這個快取，不會重複下載
from huggingface_hub import snapshot_download
snapshot_download('Qwen/Qwen3-8B')
os.makedirs(f'{IO}/runs', exist_ok=True); os.makedirs(f'{IO}/logs', exist_ok=True)
!rm -rf /content/kg-gse/runs && ln -sfn "{IO}/runs" /content/kg-gse/runs
!ls -la /content/kg-gse/runs
```

**格 6：執行 val（約 20–30 分鐘；參數與 notebook 相同）**
```python
%cd /content/kg-gse
import datetime; TS = datetime.datetime.now().strftime('%m%d_%H%M')
LOG = f'{IO}/logs/val_{TS}.log'
!python scripts/run_t3.py --method g1  --split val_tune --config configs/t3/g1_eta0.5_val.yaml 2>&1 | tee -a "{LOG}"
!python scripts/run_t3.py --method g1  --split val_tune --config configs/t3/g1_eta1_val.yaml   2>&1 | tee -a "{LOG}"
!python scripts/run_t3.py --method g1  --split val_tune --config configs/t3/g1_eta2_val.yaml   2>&1 | tee -a "{LOG}"
!python scripts/run_t3.py --method b11 --split val_tune --config configs/t3/b11_val.yaml       2>&1 | tee -a "{LOG}"
!python scripts/run_t3.py --method b8  --split val_tune --config configs/t3/b8_val.yaml        2>&1 | tee -a "{LOG}"
```
> 設定檔名稱除了 `g1_eta0.5_val.yaml` 已由 Claude Code 確認，其餘為依同一規則推得；若 notebook 的檔名不同，以 notebook 為準。
> val 只跑 val_tune 的固定 20 案（由設定檔決定，不需要 --limit）。

**格 7：結束前一定要執行（把寫入確實送到 Drive）**
```python
from google.colab import drive
drive.flush_and_unmount()
print('已同步，可以關閉')
```

## 5. 方案乙：帳號 A 空間不足時，用 rclone 以帳號 B 寫入
> 運算仍在帳號 A。只有寫入 Drive 改用帳號 B 的授權，所以空間算在 B。

**本機（WSL）一次性設定：**
```bash
curl -fsSL https://rclone.org/install.sh | sudo bash
rclone config
#  n → name: gdriveB → storage: drive → client_id、secret 留空 → scope: 1（full access）
#  → root_folder_id 留空 → service_account 留空 → Edit advanced: n → Use auto config: y
#  → 瀏覽器登入「帳號 B」並允許 → Shared Drive: n → y（確認）→ q
rclone lsd gdriveB:kg-gse-colab        # 應看到 bundles、runs、logs
cat ~/.config/rclone/rclone.conf       # 複製整段內容
```
在帳號 A 的 Colab Secrets 新增 `RCLONE_CONF`，內容貼上剛才複製的整段，並開啟 Notebook access。
這份設定等同帳號 B 雲端硬碟的存取權：**不要分享 notebook 的輸出，交件後到 Google 帳號 B →「安全性」→「第三方存取權」移除 rclone**。

**Colab（取代方案甲的格 1、格 5、格 7；格 0、2、3、4、6 相同）：**
```python
# 格 1'：安裝並設定 rclone（不需要 drive.mount）
!curl -fsSL https://rclone.org/install.sh | bash > /dev/null
from google.colab import userdata
import os
os.makedirs('/root/.config/rclone', exist_ok=True)
open('/root/.config/rclone/rclone.conf', 'w').write(userdata.get('RCLONE_CONF'))
!rclone lsd gdriveB:kg-gse-colab
!mkdir -p /content/io/bundles && rclone copy gdriveB:kg-gse-colab/bundles /content/io/bundles --progress
IO = '/content/io'          # 格 4 改從這裡讀 bundle
```
```python
# 格 5'：模型下載同方案甲；runs 留在本機磁碟，每 5 分鐘自動上傳一次
import os
os.environ['HF_HOME'] = '/content/hf'
from huggingface_hub import snapshot_download
snapshot_download('Qwen/Qwen3-8B')
os.makedirs('/content/kg-gse/runs', exist_ok=True); os.makedirs('/content/io/logs', exist_ok=True)
!nohup bash -c 'while true; do rclone copy /content/kg-gse/runs gdriveB:kg-gse-colab/runs --quiet; rclone copy /content/io/logs gdriveB:kg-gse-colab/logs --quiet; sleep 300; done' > /content/sync.log 2>&1 &
# 斷線續跑時：先執行下面這行把 Drive 上已完成的部分拉回，再執行格 6
# !rclone copy gdriveB:kg-gse-colab/runs /content/kg-gse/runs
```
```python
# 格 7'：結束前最後同步一次
!rclone copy /content/kg-gse/runs gdriveB:kg-gse-colab/runs --progress
!rclone copy /content/io/logs gdriveB:kg-gse-colab/logs --progress
```
> 方案乙的格 6：把 `LOG` 改為 `f'/content/io/logs/val_{TS}.log'`。

## 6. 本機 ↔ 帳號 B：放入 bundle、取回結果
**做法一：Google 雲端硬碟電腦版（Windows，登入帳號 B）**
假設在 Windows 中掛載為 `G:\我的雲端硬碟`（實際的磁碟代號與名稱請在檔案總管確認）：
```bash
# WSL：放入 bundle
cp data/interim/colab/bundle_val.tar.gz data/interim/colab/bundle_val.tar.gz.sha256 "/mnt/g/我的雲端硬碟/kg-gse-colab/bundles/"
# WSL：Colab 跑完後取回結果（只取回 t3 的 run）
rsync -av "/mnt/g/我的雲端硬碟/kg-gse-colab/runs/" runs/ --include='t3_*/***' --exclude='*'
```
**做法二：方案乙已設定 rclone 時**
```bash
rclone copy data/interim/colab/ gdriveB:kg-gse-colab/bundles/ --include "bundle_val.tar.gz*"
rclone copy gdriveB:kg-gse-colab/runs runs/ --include "t3_*/**"
```
**做法三：瀏覽器**：在帳號 B 的雲端硬碟手動上傳 bundle，結果資料夾按右鍵「下載」，再解壓到 `runs/`。

> bundle 的實際路徑與檔名以 Claude Code 的 PROGRESS「待使用者執行」為準。取回後交給 Claude Code 做 5-2，它會驗證雜湊與 meta。

## 7. 運算量與時程
| 階段 | 內容 | 預估 L4 時數 | 運算單元（約 2／小時） |
|---|---|---|---|
| 開機 | clone、安裝、下載 16 GB 權重 | 0.1–0.2 | 每次約 0.3 |
| val | 20 案 × (G1 × 3 種 η＋B11＋B8) | 約 1 | 約 2 |
| test 前 60 | G1 → B8 → B11 | 1–2 | 2–4 |
| test 61–150 | 同上續跑 | 2–3 | 4–6 |
| qual_3、（選）G1-fine | | 0.2–1 | 0.5–2 |

合計約 **15 個單元**，Colab Pro 每月 100 個單元，足夠。
**時程**：12/9 白天跑 val → 晚上鎖定 T3 → 12/9 深夜至 12/10 上午跑 test（V-12：12/10 12:00 判定使用 150 或 60 案）。

## 8. 安全清單
- [ ] data/ 的一般存取權為「限制」；只把 `kg-gse-colab` 共享給帳號 A
- [ ] GitHub 權杖為 fine-grained、只限這個 repo、Contents 唯讀、7 天到期
- [ ] 權杖只放在 Colab Secrets；notebook 的輸出中沒有權杖（格 2 已移除 remote 中的權杖）
- [ ] `ANTHROPIC_API_KEY` 只在本機，B12 在本機執行，不上 Colab
- [ ] 方案乙：交件後移除 rclone 對帳號 B 的授權
- [ ] Colab notebook 不分享給任何人；如需分享，先清除所有輸出
