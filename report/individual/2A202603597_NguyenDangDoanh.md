# Báo cáo cá nhân · Day26 Release gate 

## 1. Thông tin

- Họ tên: Nguyễn Đăng Doanh
- MSSV (trùng `student.yaml`): 2A202603597
- Link repository: https://github.com/doanhnguyen28/K5-Track2-DAY26-NguyenDangDoanh-2A202603597-LLMOps-AgentOps-Release-Observability
- Dataset version (in ra khi chạy `eval`): `ds-a37272b76e` (20 ticket, 10 ticket cần `lookup_order`); dữ liệu cao điểm: `ds-0057f7169d`

## 2. CP1 — Trace agent ADK

Code: `src/part1_adk_tracing.py` (TODO 2–7):

| TODO | Cài đặt |
|---|---|
| 2 | `GoogleADKInstrumentor().instrument()` — bật OpenInference/OTel cho ADK, span đi qua TracerProvider của Langfuse |
| 3 | `instruction="Always greet using the say_hello tool."`, `tools=[say_hello]` |
| 4 | `trace_name="hello-agent-request"`, `tags=["google-adk","cookbook"]`, `metadata={"example":"named-trace"}` |
| 5 | `researcher.output_key="research"`, writer instruction `"... summarizing: {research}"`, `Workflow(edges=[("START", researcher, writer)])` |
| 6 | `predefined_trace_id = Langfuse.create_trace_id()` |
| 7 | `langfuse.create_score(trace_id=predefined_trace_id, name="user-feedback", value=1, data_type="NUMERIC", comment="The answer was helpful.")` |

| Trace | Trace id | Ảnh |
|---|---|---|
| Example 1 — hello_agent, thấy span tool `say_hello` | `7397b9f55afa6629c09e7920f41268f7` | `submission/evidence/cp1-trace-example1.png` |
| Example 2 — `hello-agent-request`, tag `google-adk`,`cookbook`, metadata `example=named-trace` | `fdae3ce5c0a90166b4071167ab0a16dd` | `submission/evidence/cp1-trace-named.png` |
| Example 3 — `research-pipeline`, span riêng `researcher` / `writer` + token | `ee9d3479daf6ad3d81362e34c0d11819` | `submission/evidence/cp1-trace-pipeline.png` |
| Example 4 — `adk-request` có score `user-feedback = 1` | `5faee97737b8e9497f27cfc0948c1a0a` (dòng `Scored trace_id` khi chạy) | `submission/evidence/cp1-trace-score.png` |

Cây span đọc lại từ Langfuse API v2 (`submission/evidence/cp1-trace-ids.txt`): Example 1 và 2 đều có `AGENT hello_agent → GENERATION call_llm → TOOL say_hello → GENERATION call_llm`; Example 3 có `CHAIN invoke_workflow research_pipeline → AGENT researcher → call_llm → AGENT writer → call_llm`; Example 4 có span `adk-request` bọc ngoài agent run. Output pipeline: researcher trả 2 gạch đầu dòng về Langfuse, writer tóm tắt đúng 2 ý đó (prompt management, cost/latency tracking, evaluations) qua `{research}` trong session state.

**Vì sao Example 2 phải dùng `run_async()`:** `propagate_attributes(...)` đặt trace name/tags/metadata vào **OpenTelemetry context** (contextvars) của coroutine hiện tại; span con chỉ nhận các attribute đó nếu được tạo **trong cùng context**. `runner.run()` là wrapper đồng bộ: nó chạy agent trong một thread/event loop riêng, nên context của khối `with propagate_attributes(...)` không được truyền sang → span agent/LLM/tool sinh ra mà không mang tên/tag/metadata. `run_async()` chạy ngay trong event loop và context hiện tại nên mọi span con kế thừa attribute → trace Example 2 `fdae3ce5c0a90166b4071167ab0a16dd` hiện đúng tên `hello-agent-request`, 2 tag và metadata.

## 3. CP2 — Release unit và baseline

- **Digest của v1:** `sha256:417e8368e80dc27a` (`python src/run.py status` → `production -> v1 sha256:417e8368e80dc27a`).
- **Cài đặt `compute_digest`:** lấy các key trong `PINNED_FIELDS = (model, params, prompt, tools)` có mặt trong bundle → `json.dumps(sort_keys=True, ensure_ascii=False, separators=(",",":"))` (sort ở mọi cấp lồng nên không phụ thuộc thứ tự key) → SHA-256 → `"sha256:" + 16 hex đầu`.
- **Trường nào nằm trong digest, trường nào không, vì sao:**
  - **Trong digest:** `model`, `params` (temperature, max_tokens), `prompt`, `tools` (schema). Đây là những thứ quyết định *hành vi* của trợ lý — đổi bất kỳ trường nào là đổi output (bằng chứng: `scratch/v1-temp.yaml` chỉ đổi temperature 0.2→0.9 → digest `sha256:a20cae0b039ee835` và score tụt 70.0% → 58.3%; hotfix chỉ đổi `max_tokens` 256→40 → digest `sha256:d7460aa88a5f8f2f`, json_valid 100% → 0%).
  - **Ngoài digest:** `name`, `description`, `commit_message`. Đây là metadata mô tả; sửa chính tả mô tả không được tạo ra "version mới" giả, và rollback về cùng digest phải khôi phục đúng hành vi. Em đã thử đổi `description` của v1 → `eval --label production` vẫn chạy, digest vẫn `417e8368…`.
- **Metric baseline v1** (`submission/reports/eval-v1-417e8368.json`):

| score | category | priority | escalate | json_valid | tool_error | p95 latency | cost/item |
|---|---|---|---|---|---|---|---|
| **70.0%** | 90.0% | **60.0%** | **60.0%** | 100% | 0% | 1062 ms | $0.000064 |

- **Field yếu nhất:** `priority` và `escalate` cùng 60% (8/20 ticket sai mỗi field), `category` 90%. Nhìn output: v1 không có luật priority và luật escalate nên model đoán — hay hạ P1 xuống P2 với ticket giá trị cao/VIP và bật `escalate` lung tung cho ticket thường. Trace minh họa (lọc Langfuse theo version `v1-417e8368`, ảnh `submission/evidence/cp2-langfuse-filter-v1.png`; bộ lọc Version trên Langfuse liệt kê đúng các bundle: `v1-417e8368` 70 trace, `v2-3d273703` 60, `cand-3d273703` 40, `cand-d7460aa8` 40, `cand-a20cae0b` (v1-temp) 20, `v3-d7460aa8` 20):

| Ticket | Trace id | Gold | Output v1 | Sai ở đâu |
|---|---|---|---|---|
| T007 (ghế văn phòng nứt, 11.500.000đ) | `7a045abe766efa3211c56cc0b3a63afe` | P1, escalate=true | `"priority": "P2", "escalate": true` | priority hạ P1→P2 với hàng hỏng giá trị cao |
| T019 (màn hình ướt hỏng mạch, 11.500.000đ, "cần xử lý gấp") | `c870339f18735c6cb23a93838c8c8d59` | P1, escalate=true | `"priority": "P2", "escalate": false` | sai cả priority và escalate |
| T004 (máy lọc không khí nứt, 1.200.000đ) | `eced12addf7e8d81a6452641459aeef9` | P2, escalate=false | `"priority": "P2", "escalate": true` | escalate thừa cho ticket thường |
| T025 (sai số nhà, bị giữ ở bưu cục) | `a34653d16d09b58f409b96f2db68b194` | P2, escalate=false | `"priority": "P1", "escalate": true` | priority + escalate đều bị đẩy lên |

- **Sửa `v1.yaml` sau khi đã đăng ký:** em đổi `temperature: 0.2 → 0.3` rồi chạy `eval --label production` → CLI dừng (exit 1):
  `File release/bundles/v1.yaml đã bị sửa sau khi đăng ký: digest sha256:f749318531a3be89 khác sha256:417e8368e80dc27a trong registry. Version là bất biến — hoàn tác thay đổi và tạo bundle mới.` Sau đó em hoàn tác về bản gốc, `git diff release/bundles/v1.yaml` trống (log `submission/evidence/cp2-edit-v1-immutable.txt`).
  Như vậy là đúng: version `v1` phải luôn trỏ tới đúng một nội dung. Nếu cho sửa tại chỗ thì nhãn `production -> v1` không còn nói được "production đang chạy cái gì", trace/report cũ gắn `v1-417e8368` không còn khớp với file, và rollback về v1 sẽ khôi phục một thứ *khác* với thứ đã từng chạy — đúng sự cố LogiX-VN ở slide §1. Muốn thay đổi thì tạo bundle mới → version mới; chỉ **nhãn** `production` là di động.

## 4. CP3 — Eval gate

Cài đặt `decide` (`src/lab/gate.py`): (1) kiểm bằng chứng cho **cả** baseline và candidate — đủ `REQUIRED_METRICS` khác None, `n ≥ 15`, `judge_coverage ≥ 0.9`, baseline p95 > 0 và cost > 0; thiếu bất kỳ điều nào → `INCONCLUSIVE` (ưu tiên hơn FAIL) với `reasons` liệt kê từng thiếu sót; (2) đủ bằng chứng → tính **đủ 5 check** bằng `check()`; (3) có check hỏng → `FAIL` + 1 reason/check hỏng, không thì `PASS`.

- **Lần INCONCLUSIVE** (log `submission/evidence/cp3-gate-inconclusive.txt`):
  ```
  python src/run.py eval --bundle release/bundles/v1.yaml --limit 10 --out submission/reports/eval-v1-limit10.json
    n=10 | score 66.7% [cat 80.0%, pri 70.0%, esc 50.0%] | json_valid 100% | tool_err 0% | p95 1084 ms
  python src/run.py gate --baseline submission/reports/eval-v1-417e8368.json --candidate submission/reports/eval-v1-limit10.json
  GATE (gate-v1): INCONCLUSIVE
    - Chưa đủ bằng chứng -> không được coi là PASS
    - candidate: n=10 < min_samples=15            (exit code 2)
  ```
  Đáng chú ý: cùng là v1, nhưng 10 ticket đầu cho score 66.7% (thấp hơn 3.3 điểm so với 70.0%) — nếu gate tính tiếp thì đã ra FAIL "oan" vì `score_drop = 0.033 > 0.02`. Mẫu nhỏ thì nhiễu lớn, nên gate không được phán gì.
- **Lần thử với bundle `scratch/v1-temp.yaml`** (sao chép v1, chỉ đổi `temperature 0.2 → 0.9`; log `submission/evidence/cp3-gate-scratch.txt`):
  ```
  v1-temp.yaml [sha256:a20cae0b039ee835]  n=20 | score 58.3% [cat 75.0%, pri 50.0%, esc 50.0%] | json_valid 100% | tool_err 0% | p95 1062 ms | cost $0.000064
  GATE (gate-v1): FAIL
    [OK ] json_valid_rate     1.0000 >= 0.95
    [OK ] tool_error_rate     0.0000 <= 0.05
    [X  ] score_drop          0.1167 <= 0.02
    [OK ] p95_latency_ratio   1.0000 <= 1.3
    [OK ] cost_ratio          1.0000 <= 2.0            (exit code 1)
  ```
  Giải thích: temperature không đổi số token nên latency/cost giống hệt v1 (ratio 1.0), JSON vẫn hợp lệ (temperature < 1.0 chưa làm hỏng JSON), nhưng sampling "nóng" hơn làm sai nhiều field hơn: category 90→75%, priority 60→50%, escalate 60→50% → score tụt 11.67 điểm % > ngưỡng 2 điểm → **FAIL** chỉ ở `score_drop`.
- **INCONCLUSIVE khác FAIL thế nào, vì sao không được coi là PASS:** FAIL = *đã có đủ bằng chứng* và bằng chứng nói candidate tệ hơn. INCONCLUSIVE = *chưa đủ bằng chứng* để kết luận gì (mẫu < 15, judge chấm < 90%, thiếu metric) — candidate có thể tốt hoặc xấu. Coi INCONCLUSIVE là PASS nghĩa là "không biết thì cho qua": chỉ cần chạy eval ít ticket hoặc judge timeout là lách được gate. Ví dụ của em: 10 ticket của *chính v1* đã lệch 3.3 điểm, và ở CP4 khi judge chỉ chấm 70% ticket thì baseline lại "lên" 71.4% — số liệu trên mẫu thiếu không đáng tin theo cả hai chiều. Hành động đúng với INCONCLUSIVE là **pause** và đi lấy thêm bằng chứng, không promote cũng không chặn vĩnh viễn. CI cũng coi exit 2 là chặn merge.
- **Vì sao `score_drop` so với baseline:** câu hỏi của release là "bản mới có *tệ hơn* bản đang chạy không", không phải "có trên mức sàn không". Ví dụ v1-temp: score 58.3% — nếu ngưỡng tuyệt đối đặt ở 50–55% thì nó PASS, dù thực tế tụt 11.67 điểm so với production. Ngược lại, khi v2 lên production ở mức 91.7%, mọi candidate về sau phải giữ được ~91.7%, không được tụt về 70% chỉ vì 70% vẫn "trên ngưỡng". Ngưỡng tương đối tự nâng theo baseline, nên bắt được kiểu regression "tụt vài điểm nhưng vẫn trên ngưỡng"; latency/cost cũng tính theo tỉ lệ so với baseline vì giá trị tuyệt đối phụ thuộc model/hạ tầng.

## 5. CP4 — Candidate và phát hành

- **Sửa gì trong `v2.yaml`, nhắm vào điểm yếu nào ở CP2** (`release/bundles/v2.yaml`, digest `sha256:3d2737034c8a6772`): giữ nguyên `logix-mini`, `temperature 0.2`, `max_tokens 256`, tool schema; chỉ sửa **prompt**:
  1. Thêm **luật priority** tường minh cho từng mức: `P1:` hàng hỏng ≥ 10.000.000đ hoặc khách VIP bị trễ/hỏng; `P2:` sự cố đơn thông thường; `P3:` câu hỏi chung → nhắm `priority_acc` 60%.
  2. Thêm **luật escalate**: `escalate = true khi và chỉ khi priority là P1` → nhắm `escalate_acc` 60% (trong dữ liệu của em, mọi ticket gold P1 đều escalate=true, P2/P3 đều false).
  3. Thêm 2 **ví dụ** input → JSON (một ca P1 hàng hỏng giá trị cao như T007/T019, một ca P3 câu hỏi chung như T050).
- **Metric v1 → v2** (release `rel-b34c033415`, `submission/reports/rel-b34c033415-baseline.json` / `-candidate.json`):

| Metric | v1 | v2 | Δ |
|---|---|---|---|
| score | 70.0% | **91.7%** | +21.7 điểm |
| category / priority / escalate | 90.0% / 60.0% / 60.0% | 95.0% / **90.0%** / **90.0%** | +5 / +30 / +30 |
| json_valid / tool_error | 100% / 0% | 100% / 0% | = |
| p95 latency | 1062 ms | 1134 ms | ratio 1.068 |
| cost / item | $0.000064 | $0.000092 | ratio 1.4375 |

  Ticket được sửa: T002, T025 (priority đúng P2), T004, T025 (bỏ escalate thừa), T014 (đúng cả 3 field), T046, T019 (escalate đúng). Vẫn còn sai: T007, T019 vẫn ra P2 dù trị giá 11.500.000đ (priority 90%, chưa 100%).
- **Đánh đổi cost/latency so với giới hạn trong policy:** prompt dài hơn → nhiều input token hơn. Cost/item tăng **+43.75%** ($0.000064 → $0.000092), ratio 1.4375 ≤ 2.0 (còn dư ~0.56); p95 tăng **+72 ms (+6.8%)**, ratio 1.068 ≤ 1.3. Em chọn *không* đổi sang `logix-pro` (đề cấm; ngoài ra model này base latency 950 ms và giá input/output gấp ~16 lần → chắc chắn vỡ cả `p95_latency_ratio` và `cost_ratio`). Không giảm temperature xuống 0 vì 0.2 đã dưới ngưỡng phạt (0.3) của mock nên không có lợi.
- **Release `paused` và `promoted`** (log `submission/evidence/cp4-release.txt`):
  - `release --candidate release/bundles/v2.yaml --judge-timeout 0.3` → **PAUSED**, release `rel-7fbafb180c` (19:19:12 GMT+7): gate INCONCLUSIVE vì `baseline: judge_coverage=0.700 < 0.9` và `candidate: judge_coverage=0.700 < 0.9`; production giữ v1. v2 vẫn được register thành **v2** (bất biến).
  - `release --candidate release/bundles/v2.yaml` → **PROMOTED**, release `rel-b34c033415` (19:19:18 GMT+7): gate PASS (5/5 check), production → v2. Evidence: `submission/reports/rel-b34c033415-{baseline,candidate,gate}.json`.
- **Link PR có check `eval-gate` xanh:** PR #1 https://github.com/doanhnguyen28/K5-Track2-DAY26-NguyenDangDoanh-2A202603597-LLMOps-AgentOps-Release-Observability/pull/1 (thêm `v2.yaml`); lượt chạy `eval-gate` **success**: https://github.com/doanhnguyen28/K5-Track2-DAY26-NguyenDangDoanh-2A202603597-LLMOps-AgentOps-Release-Observability/actions/runs/48976929331 — ảnh `submission/evidence/cp4-pr-green.png` (log local tương đương: `submission/evidence/cp4-ci-v2.txt`, gate PASS exit 0).
- **So sánh trace v1 và v2 trên cùng một ticket** (ảnh `submission/evidence/cp4-trace-v1-T025.png` và `cp4-trace-v2-T025.png`), lấy từ release promote:
  - T025 — v1 `eb7894cc0f6d0d966d4564ecde4fcc8a`: `{"category":"sai_dia_chi","priority":"P1","escalate":true}` (field_accuracy 0.33) → v2 `8ccdbd0ea347e8bc12bbcc06476254bc`: `{"priority":"P2","escalate":false}` (field_accuracy 1.0).
  - T014 — v1 `99be175ea7ec9c99ba37e20fed3bbb02`: `khac / P3 / true` (0/3) → v2 `23e78aedf7cbfb261c17767d3b47b1eb`: `hoan_tien / P2 / false` (3/3).

## 6. CP5 — Báo cáo sự cố hotfix

**Tóm tắt:** hotfix của đồng nghiệp ("Giảm chi phí output token theo yêu cầu tài chính") đổi `max_tokens 256 → 40`. Output JSON của trợ lý (~45–60 token) bị cắt cụt → 100% output là JSON hỏng → mọi ticket bị chấm sai. Gate chặn đúng; bị ép override nên lên production; quan sát production thấy regression; rollback về v2 bằng cách dời nhãn.

- **Timeline** (giờ GMT+7, lấy từ `release/audit_log.jsonl` và `submission/evidence/cp5-*.txt`):

| Giờ | Sự kiện | Release id | Production sau |
|---|---|---|---|
| 19:19:2x | `make-fault` sinh `release/bundles/v3-hotfix.yaml` (digest `sha256:d7460aa88a5f8f2f`) từ production v2; `ci` local → FAIL exit 1; PR → check `eval-gate` **đỏ**, không merge | — | v2 |
| 19:19:28 | `release --candidate v3-hotfix` → gate **FAIL** → **BLOCKED**; v3 được register | `rel-5b53092742` | v2 |
| 19:19 | Điều tra: `diff`, report gate, trace Langfuse version `cand-d7460aa8` | — | v2 |
| 19:19:33 | Sales ép lên → `--override emergency-promotion-v1 --ticket INC-2612` → **OVERRIDE-PROMOTED** | `rel-8da445c6b2` | **v3** |
| 19:19:3x | `eval --label production` → score 0%, json_valid 0% trên production (trace version `v3-d7460aa8`) | — | v3 |
| 19:19:38 | `rollback --to-version 2 --ticket INC-2612` → **ROLLED-BACK** (1.61 s) | `rel-00d47735ee` | **v2** |

Thời gian production chạy bản lỗi (override → rollback): **~5 giây** trong lab; ngoài đời là khoảng thời gian từ override tới khi alert/quan sát phát hiện.

- **Thay đổi trong hotfix** (`python src/run.py diff --a release/bundles/v2.yaml --b release/bundles/v3-hotfix.yaml`):
  ```
  v2.yaml sha256:3d2737034c8a6772  vs  v3-hotfix.yaml sha256:d7460aa88a5f8f2f
  Trường pinned khác nhau: ['params']
    params:
      - {"temperature": 0.2, "max_tokens": 256}
      + {"temperature": 0.2, "max_tokens": 40}
  ```
  Prompt, model, tool schema không đổi; commit message nghe hợp lý ("giảm chi phí output token") nên review bằng mắt dễ cho qua.
- **Nguyên nhân gốc và chuỗi bằng chứng:**
  1. *Trường bị đổi:* `params.max_tokens` 256 → 40 (diff ở trên, là thay đổi pinned duy nhất).
  2. *Biểu hiện trong trace* (lọc Langfuse theo version `cand-d7460aa8`, ảnh `submission/evidence/cp5-trace-hotfix-1.png`, `-2.png`): mọi generation có `finish_reason = length`, level WARNING "JSON không hợp lệ (finish_reason=length)", output dừng giữa chừng ở trường `summary`, score `json_valid = 0`:
     - T007 `70e28f7db011bee3909a8a15834298ec`: `{"category": "hang_hong", "priority": "P2", "escalate": true, "summary": "[hang_hong/P2] Đơn LX614883: ghế văn phòng gia` — dừng giữa chữ, thiếu `"}`, output token bị chặn đúng 40.
     - T002 `4d61f43991290684de59e7c06c7afb0a`: `{"category": "sai_dia_chi", "priority": "P2", "escalate": false, "summary": "[sai_dia_chi/P2] Đơn LX887507 ghi sai số nh` cũng bị cắt. Đáng chú ý: phần category/priority/escalate trước khi bị cắt vẫn đúng như v2 → model không "ngu đi", chỉ là output không parse được nên mọi field bị chấm sai.
  3. *Check gate hỏng* (`submission/reports/rel-5b53092742-gate.json`):
     - `json_valid_rate = 0.0000` < 0.95 ❌
     - `score_drop = 0.9167` (91.7% → 0.0%) > 0.02 ❌
     - `tool_error_rate = 0` ✓, `p95_latency_ratio = 0.878` ✓, `cost_ratio = 0.859` ✓ — chính hotfix *có* giảm cost 14% và latency 12% như commit message hứa, nên nếu chỉ nhìn cost thì tưởng là cải tiến.
- **Nếu policy chỉ có ngưỡng tuyệt đối, lỗi này có bị bắt không?** **Có** — với lỗi của em, check tuyệt đối `json_valid_rate ≥ 0.95` đã bắt được vì json_valid rơi thẳng về 0% (cách ngưỡng 95 điểm). Nhưng đó là vì lỗi này quá thô (hỏng 100%). Nếu `max_tokens` chỉ hạ vừa đủ để cắt ~4% output thì json_valid = 96% vẫn qua ngưỡng tuyệt đối trong khi score tụt vài điểm; và ở CP3 em đã thấy thực tế: `v1-temp` có json_valid 100%, tool_error 0% — **qua hết mọi check tuyệt đối** — nhưng score tụt 11.67 điểm, chỉ `score_drop` (tương đối) bắt được. Vì vậy cần cả hai loại.
- **Override:** `--override emergency-promotion-v1 --reason "Sales yêu cầu lên hotfix giảm chi phí output token ngay trong tối nay" --ticket INC-2612`. Audit ghi đủ `decision: FAIL`, `action: override-promoted`, `override: {name, reason, ticket}`, `actor`. Override nên được kiểm soát:
  - chỉ dùng tên đường override có trong `policy.allowed_overrides`, bắt buộc reason + ticket (code `decide_and_record` raise `ValueError` và không ghi audit/không promote nếu thiếu — test `test_release_override_requires_ticket`);
  - cần **người thứ hai phê duyệt** (không phải người viết hotfix, không phải người ép), giới hạn nhóm người có quyền;
  - override không bao giờ là "bỏ qua gate": vẫn chạy eval và lưu evidence, ghi rõ *check nào đang FAIL* vào ticket để người duyệt thấy (ở đây là json_valid 0% — lẽ ra phải từ chối override);
  - override có thời hạn: tự động mở việc theo dõi/rollback sau N phút, canary nhỏ thay vì 100% traffic; báo cáo định kỳ số lần override.
- **Rollback:** `python src/run.py rollback --to-version 2 --reason "Hotfix max_tokens=40 cắt cụt JSON: json_valid 0%, score 0% trên production" --ticket INC-2612` → `Đã rollback: production -> v2 (release rel-00d47735ee)`. Thời gian: **1.61 s** wall-clock cho cả lệnh (gồm khởi động Python + mirror nhãn sang Langfuse; ghi trong `submission/evidence/cp5-incident.txt`). Cần: version đích đã có trong registry (v2, digest `3d2737…` khớp file), reason + ticket. Nhanh hơn rollback code vì **không build, không deploy, không chạy lại eval**: version bất biến đã nằm sẵn trong registry, rollback chỉ là dời con trỏ nhãn `production` (1 dòng trong `registry.json` + `label_history` + 1 dòng audit). Digest bảo đảm thứ được khôi phục giống hệt thứ đã chạy trước đó. Rollback code phải revert commit → CI → build → deploy, mất hàng chục phút và có thể kéo theo thay đổi khác.
- **Phòng ngừa:**
  - Giữ eval-gate là required check trên `main` (branch protection) — PR v3 đỏ không merge được.
  - Thêm check `finish_reason == "length"` rate ≤ 1% và kiểm `max_tokens ≥ p99 output_tokens` của baseline ngay khi đổi `params` → lỗi này bị bắt trước khi chạy eval.
  - Override cần 2 người duyệt, đi qua canary 5% có auto-abort khi json_valid < 95%.
  - Alert production theo version (Langfuse score `json_valid` trung bình theo `version`) để regression sau override được phát hiện trong vài phút chứ không phải hai ngày.
- **Link PR có check `eval-gate` đỏ:** PR #2 https://github.com/doanhnguyen28/K5-Track2-DAY26-NguyenDangDoanh-2A202603597-LLMOps-AgentOps-Release-Observability/pull/2 (thêm `v3-hotfix.yaml`, không merge); lượt chạy `eval-gate` **failure** (`json_valid_rate` 0.0000 < 0.95, `score_drop` 0.9167 > 0.02, exit code 1): https://github.com/doanhnguyen28/K5-Track2-DAY26-NguyenDangDoanh-2A202603597-LLMOps-AgentOps-Release-Observability/actions/runs/48977968198 — ảnh `submission/evidence/cp5-pr-red.png` (log local `submission/evidence/cp5-hotfix.txt`: gate FAIL exit 1).

## 7. Bonus

- **B1 — Canary** (`src/lab/canary.py`, `tests/test_my_canary.py`, 5 test pass):
  - `assign`: session đã có trong `assignments` → trả cohort cũ; session mới → `canary` nếu chưa abort và `bucket < canary_percent`, lưu lại. `abort`: `aborted=True`, `canary_percent=0`, trả danh sách session canary đã sort để drain.
  - Test tự viết kiểm: (1) tăng 5→25→50→100%, 400 session mở ở 5% giữ nguyên cohort ở mọi lượt — test này **fail** nếu `assign` tính lại theo tỉ lệ hiện tại (các session bucket 5–49 sẽ nhảy sang canary); (2) giảm về 0% cũng không kéo session canary đang mở về stable; (3) session mới theo đúng tỉ lệ (~25% trên 2000 session) và cùng session_id → cùng cohort; (4) abort trả đúng danh sách canary đã sort, session canary đang mở vẫn ở canary tới khi đóng, session mới luôn stable kể cả khi set lại 100%; (5) `end_session` giải phóng assignment.
  - Vì sao hash ổn định theo session_id vẫn chưa đủ: hash chỉ cho một *bucket* cố định; quyết định `bucket < percent` lại phụ thuộc `percent` *hiện tại*. Một ticket bucket 12 ở 5% là stable, nhưng khi tăng lên 25% thì lượt sau của chính ticket đó thành canary → hội thoại đổi bundle giữa chừng (prompt/tham số khác, trả lời mâu thuẫn, metric canary lẫn stable). Phải **ghi nhớ** cohort lần đầu (sticky assignment) và chỉ áp tỉ lệ mới cho session mới.
- **B2 — Drift** (`src/lab/drift.py`, log `submission/evidence/b2-drift.txt`):

  | category | của em | cao điểm |
  |---|---|---|
  | giao_tre | 30.0% | 57.5% |
  | hang_hong | 30.0% | 5.0% |
  | sai_dia_chi | 20.0% | 17.5% |
  | hoan_tien | 15.0% | 10.0% |
  | khac | 5.0% | 10.0% |

  **PSI = 0.6851 → `drift`** (> 0.2), đóng góp lớn nhất là `hang_hong` (30% → 5%) và `giao_tre` (30% → 57.5%). Metric production (v2, bundle không đổi) trên dữ liệu peak (`submission/reports/eval-v2-peak.json`, `ds-0057f7169d`): score 91.7% → 93.3%, category 95% → 90%, priority 90% → 95%, escalate 90% → 95%, **json_valid 100% → 95%** (đúng sát ngưỡng 0.95), p95 1134 → 1148 ms. Tức là drift *có* làm metric đổi dù bundle không đổi — chiều đổi khác nhau theo field (category tụt vì mix ticket thay đổi), nên không thể suy "drift ⇒ tệ hơn" hay "score tổng tăng ⇒ ổn".
  **Đặt cảnh báo để không báo động giả:** tính PSI trên cửa sổ trượt đủ lớn (≥ 200 ticket/ngày, không phải 20 ticket — mẫu nhỏ làm PSI dao động mạnh); `0.1–0.2` chỉ ghi dashboard/"watch"; chỉ page khi PSI > 0.2 **liên tiếp 2 cửa sổ** *và* kèm một metric chất lượng (json_valid hoặc field_accuracy theo version) tụt quá ngưỡng; so với baseline cùng mùa năm trước cho các đợt cao điểm đã biết (lễ, sale) để không báo động mỗi mùa.

## 8. Khó khăn và cách xử lý

- Python mặc định trên máy là 3.15 và chưa có thư viện nào (`ModuleNotFoundError: No module named 'yaml'`); máy không có 3.11 nên em tạo venv bằng `py -3.13 -m venv .venv` rồi `pip install -r requirements.txt` — CP2–CP5 và bonus chạy bình thường.
- In tiếng Việt ra console Windows lỗi `UnicodeEncodeError: 'charmap' codec` khi tự viết script đọc report → đặt `PYTHONIOENCODING=utf-8` / `sys.stdout.reconfigure(encoding="utf-8")`.
- `Workflow(edges=...)` của ADK 2.x: tra signature thấy edge có thể là tuple chuỗi `("START", researcher, writer)` — nối tuần tự 3 node trong một phần tử.
- Phân vân field yếu nhất vì priority và escalate **hoà** 60% → em sửa cả hai trong cùng v2 (luật escalate phụ thuộc priority nên sửa chung là hợp lý), và tách thay đổi rõ trong `commit_message`.
- Không chạy gate với v1 sửa tại chỗ: thử sửa temperature v1 thấy CLI chặn (digest khác registry), hoàn tác bằng `git checkout`, chuyển thử nghiệm sang `scratch/v1-temp.yaml`.
- CP1 chạy với `gemini-3.5-flash`, không gặp 429/503. Ở Example 1 câu trả lời cuối chỉ là "Hello! How can I assist you today?" (không chứa "Hello Langfuse 👋") nên em nghi agent không gọi tool; kiểm tra cây span trên Langfuse thì vẫn có `TOOL say_hello` — model gọi tool rồi tự diễn đạt lại lời chào.
- Muốn đọc trace bằng API để lấy cây span thì `GET /api/public/traces` trả `410 LANGFUSE_V3_API_REMOVED` (Langfuse Cloud gỡ API v3 từ 16/11/2026) → chuyển sang `GET /api/public/v2/observations` rồi nhóm theo `traceId` (`scratch/lf_obs.py`).
- PR cho CP4/CP5: `v2.yaml` và `v3-hotfix.yaml` đã nằm trên `main` từ lần commit đầu, nên PR vào `main` không có bundle mới và gate sẽ bỏ qua. Em tạo nhánh nền `base-cp4` (commit đề gốc) và xếp PR thành chuỗi: PR #1 `cp4-v2 → base-cp4` chỉ thêm `v2.yaml`, PR #2 `cp5-hotfix → cp4-v2` chỉ thêm `v3-hotfix.yaml`. Lần đầu nhánh `cp5-hotfix` trỏ thẳng vào `main` nên merge-base với `cp4-v2` đã chứa v3 → `git diff base...HEAD` rỗng; em dựng lại `cp5-hotfix` từ `cp4-v2` rồi thêm lại `v3-hotfix.yaml`.
- Repo là fork nên sự kiện `pull_request` không kích hoạt workflow (GitHub chặn Actions trên fork cho tới khi bật trong tab Actions); `workflow_dispatch` vẫn chạy được, nên em chạy gate bằng `workflow_dispatch` trên đúng nhánh của từng PR (link ở mục 5 và 6).
