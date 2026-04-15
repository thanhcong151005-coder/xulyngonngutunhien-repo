from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import streamlit as st

try:
    import yaml
except Exception:  # pragma: no cover
    yaml = None


st.set_page_config(
    page_title="Meta-level Reasoning Demo Viewer",
    page_icon="🧠",
    layout="wide",
)


def safe_read_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return rows


@st.cache_data(show_spinner=False)
def load_run_file(path_str: str) -> List[Dict[str, Any]]:
    return safe_read_jsonl(Path(path_str))


@st.cache_data(show_spinner=False)
def load_yaml_file(path_str: str) -> Any:
    if yaml is None:
        return None
    path = Path(path_str)
    if not path.exists():
        return None
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


@st.cache_data(show_spinner=False)
def load_json_file(path_str: str) -> Any:
    path = Path(path_str)
    if not path.exists():
        return None
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


@st.cache_data(show_spinner=False)
def load_image_bytes(path_str: str) -> Optional[bytes]:
    path = Path(path_str)
    if not path.exists():
        return None
    return path.read_bytes()


@st.cache_data(show_spinner=False)
def build_overview_df(path_str: str) -> pd.DataFrame:
    rows = load_run_file(path_str)
    data: List[Dict[str, Any]] = []
    for row in rows:
        actions = row.get("actions") or []
        messages = row.get("messages") or []
        pred_tool_calls = extract_predicted_tool_calls(messages)
        data.append(
            {
                "id": row.get("id"),
                "template": row.get("question_template", "Unknown"),
                "question": row.get("question", ""),
                "answer": stringify(row.get("answer")),
                "pred": stringify(row.get("pred")),
                "correct": bool(row.get("correct", False)),
                "error": bool(row.get("error", False)),
                "data_availability": row.get("data_availability", ""),
                "answerable": row.get("answerable", ""),
                "essential_steps": len(actions),
                "predicted_tool_calls": len(pred_tool_calls),
                "essential_tool_names": ", ".join(action.get("name", "") for action in actions),
                "predicted_tool_names": ", ".join(call.get("name", "") for call in pred_tool_calls),
            }
        )
    return pd.DataFrame(data)


@st.cache_data(show_spinner=False)
def find_run_files(project_root_str: str) -> List[Path]:
    project_root = Path(project_root_str)
    runs_dir = project_root / "eval" / "runs"
    if not runs_dir.exists():
        return []
    return sorted(runs_dir.glob("*.jsonl"))


@st.cache_data(show_spinner=False)
def find_summary_images(project_root_str: str) -> List[Path]:
    project_root = Path(project_root_str)
    results_dir = project_root / "eval" / "results"
    if not results_dir.exists():
        return []
    return sorted(results_dir.glob("*.png"))


@st.cache_data(show_spinner=False)
def load_tool_schema(project_root_str: str) -> Dict[str, Dict[str, Any]]:
    schema_path = Path(project_root_str) / "frankenstein" / "tools" / "tool_schema.jsonl"
    tools: Dict[str, Dict[str, Any]] = {}
    if not schema_path.exists():
        return tools
    with schema_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
                func = item.get("function", {})
                name = func.get("name")
                if name:
                    tools[name] = func
            except json.JSONDecodeError:
                continue
    return tools


@st.cache_data(show_spinner=False)
def parse_report_summary(path_str: str) -> pd.DataFrame:
    content = load_yaml_file(path_str)
    if not content or not isinstance(content, dict):
        return pd.DataFrame()
    nodes = content.get("nodes") or []
    rows = []
    for node in nodes:
        rows.append(
            {
                "call_index": node.get("call_index"),
                "tool_name": node.get("tool_name") or node.get("tool_id"),
                "result": shorten(stringify(node.get("result")), 120),
                "note": node.get("note", ""),
            }
        )
    return pd.DataFrame(rows)



def stringify(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        try:
            return json.dumps(value, ensure_ascii=False)
        except Exception:
            return str(value)
    return str(value)



def shorten(value: str, max_len: int = 160) -> str:
    return value if len(value) <= max_len else value[: max_len - 1] + "…"



def extract_predicted_tool_calls(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    calls: List[Dict[str, Any]] = []
    for msg in messages:
        if msg.get("role") != "assistant":
            continue
        for tool_call in msg.get("tool_calls", []) or []:
            fn = tool_call.get("function", {})
            args = fn.get("arguments", {})
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except Exception:
                    pass
            calls.append(
                {
                    "id": tool_call.get("id"),
                    "name": fn.get("name"),
                    "arguments": args,
                }
            )
    return calls



def extract_tool_outputs(messages: List[Dict[str, Any]]) -> Dict[str, Any]:
    outputs: Dict[str, Any] = {}
    for msg in messages:
        if msg.get("role") == "tool":
            outputs[msg.get("tool_call_id")] = msg.get("content")
    return outputs



def build_tool_call_table(messages: List[Dict[str, Any]]) -> pd.DataFrame:
    calls = extract_predicted_tool_calls(messages)
    outputs = extract_tool_outputs(messages)
    rows: List[Dict[str, Any]] = []
    for idx, call in enumerate(calls, start=1):
        rows.append(
            {
                "step": idx,
                "tool_name": call.get("name"),
                "arguments": stringify(call.get("arguments")),
                "output": shorten(stringify(outputs.get(call.get("id"))), 220),
            }
        )
    return pd.DataFrame(rows)



def build_essential_actions_table(actions: List[Dict[str, Any]]) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for idx, action in enumerate(actions, start=1):
        rows.append(
            {
                "step": idx,
                "tool_name": action.get("name"),
                "arguments": stringify(action.get("arguments")),
                "result": shorten(stringify(action.get("result")), 220),
            }
        )
    return pd.DataFrame(rows)



def build_simple_match_summary(actions: List[Dict[str, Any]], messages: List[Dict[str, Any]]) -> Tuple[int, int, int]:
    essential = [a.get("name") for a in actions if a.get("name") not in {None, "think", "final_answer"}]
    predicted = [c.get("name") for c in extract_predicted_tool_calls(messages) if c.get("name") not in {None, "think", "final_answer"}]

    essential_remaining = essential.copy()
    matched = 0
    for name in predicted:
        if name in essential_remaining:
            matched += 1
            essential_remaining.remove(name)

    missed = len(essential_remaining)
    extra = max(len(predicted) - matched, 0)
    return matched, missed, extra



def get_project_root_candidates() -> List[Path]:
    candidates = [Path.cwd(), Path(__file__).resolve().parent]
    unique: List[Path] = []
    seen = set()
    for p in candidates:
        p = p.resolve()
        if str(p) not in seen:
            unique.append(p)
            seen.add(str(p))
    return unique



def detect_project_root() -> Optional[Path]:
    for base in get_project_root_candidates():
        if (base / "eval" / "runs").exists() and (base / "frankenstein" / "tools").exists():
            return base
        # one level deeper fallback
        for child in base.iterdir() if base.exists() else []:
            if child.is_dir() and (child / "eval" / "runs").exists() and (child / "frankenstein" / "tools").exists():
                return child
    return None



def render_sidebar() -> Tuple[Path, Path]:
    detected = detect_project_root()
    default_root = str(detected) if detected else str(Path.cwd())

    st.sidebar.header("Cấu hình")
    project_root_str = st.sidebar.text_input("Thư mục project", value=default_root)
    project_root = Path(project_root_str).expanduser()

    run_files = find_run_files(str(project_root)) if project_root.exists() else []
    if not run_files:
        st.sidebar.error("Không tìm thấy thư mục eval/runs. Hãy đặt app.py trong root của project hoặc nhập đúng đường dẫn.")
        st.stop()

    run_labels = {f.name: f for f in run_files}
    default_run_name = run_files[0].name
    selected_run_name = st.sidebar.selectbox("Chọn file run", options=list(run_labels.keys()), index=0)
    selected_run = run_labels[selected_run_name]

    st.sidebar.caption(f"Số file run: {len(run_files)}")
    return project_root, selected_run



def render_overview(project_root: Path, selected_run: Path, df: pd.DataFrame) -> None:
    st.title("🧠 Meta-level Reasoning Demo Viewer")
    st.caption("Dashboard Streamlit để trực quan hoá kết quả demo tool-use từ repo supplementary material.")

    run_name = selected_run.stem
    accuracy = float(df["correct"].mean()) if not df.empty else 0.0
    error_rate = float(df["error"].mean()) if not df.empty else 0.0
    avg_steps = float(df["predicted_tool_calls"].mean()) if not df.empty else 0.0
    avg_essential = float(df["essential_steps"].mean()) if not df.empty else 0.0

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Run", run_name)
    c2.metric("Accuracy", f"{accuracy:.1%}")
    c3.metric("Error rate", f"{error_rate:.1%}")
    c4.metric("Avg tool calls", f"{avg_steps:.2f}")

    c5, c6 = st.columns(2)
    c5.metric("Số câu", f"{len(df)}")
    c6.metric("Avg essential actions", f"{avg_essential:.2f}")

    with st.expander("Ảnh kết quả có sẵn trong repo", expanded=False):
        images = find_summary_images(str(project_root))
        if not images:
            st.info("Không tìm thấy ảnh tổng hợp trong eval/results.")
        else:
            cols = st.columns(2)
            for i, img_path in enumerate(images):
                img_bytes = load_image_bytes(str(img_path))
                if img_bytes:
                    cols[i % 2].image(img_bytes, caption=img_path.name, width='stretch')

    left, right = st.columns([1.2, 1])
    with left:
        st.subheader("Độ chính xác theo template")
        by_template = (
            df.groupby("template", dropna=False)["correct"]
            .agg([("accuracy", "mean"), ("count", "size")])
            .reset_index()
            .sort_values("accuracy", ascending=False)
        )
        if not by_template.empty:
            chart_df = by_template.set_index("template")[["accuracy"]]
            st.bar_chart(chart_df, height=350)
            st.dataframe(by_template, width='stretch', hide_index=True)
        else:
            st.info("Không có dữ liệu để hiển thị.")

    with right:
        st.subheader("Phân bố kết quả")
        outcome_counts = pd.DataFrame(
            {
                "Loại": ["Correct", "Incorrect", "Has error", "No error"],
                "Số lượng": [
                    int(df["correct"].sum()),
                    int((~df["correct"]).sum()),
                    int(df["error"].sum()),
                    int((~df["error"]).sum()),
                ],
            }
        )
        st.dataframe(outcome_counts, width='stretch', hide_index=True)

        question_template_counts = (
            df.groupby("template", dropna=False).size().reset_index(name="count").sort_values("count", ascending=False)
        )
        if not question_template_counts.empty:
            st.subheader("Số câu theo template")
            st.bar_chart(question_template_counts.set_index("template")[["count"]], height=260)



def render_case_view(project_root: Path, selected_run: Path, df: pd.DataFrame, rows: List[Dict[str, Any]]) -> None:
    st.header("Xem từng case")

    templates = ["Tất cả"] + sorted(x for x in df["template"].dropna().unique().tolist())
    col1, col2, col3 = st.columns([1.2, 1, 1])
    with col1:
        template_filter = st.selectbox("Lọc theo template", templates)
    with col2:
        correctness_filter = st.selectbox("Lọc theo độ đúng", ["Tất cả", "Đúng", "Sai"])
    with col3:
        error_filter = st.selectbox("Lọc theo lỗi tool", ["Tất cả", "Có lỗi", "Không lỗi"])

    filtered_df = df.copy()
    if template_filter != "Tất cả":
        filtered_df = filtered_df[filtered_df["template"] == template_filter]
    if correctness_filter == "Đúng":
        filtered_df = filtered_df[filtered_df["correct"]]
    elif correctness_filter == "Sai":
        filtered_df = filtered_df[~filtered_df["correct"]]
    if error_filter == "Có lỗi":
        filtered_df = filtered_df[filtered_df["error"]]
    elif error_filter == "Không lỗi":
        filtered_df = filtered_df[~filtered_df["error"]]

    st.dataframe(
        filtered_df[["id", "template", "question", "pred", "answer", "correct", "error"]],
        width='stretch',
        hide_index=True,
        height=260,
    )

    if filtered_df.empty:
        st.warning("Không có case nào khớp bộ lọc hiện tại.")
        return

    case_ids = filtered_df["id"].tolist()
    selected_case_id = st.selectbox("Chọn case ID", case_ids)
    row = next(item for item in rows if item.get("id") == selected_case_id)

    messages = row.get("messages") or []
    actions = row.get("actions") or []
    matched, missed, extra = build_simple_match_summary(actions, messages)

    top1, top2, top3 = st.columns(3)
    top1.metric("Matched tool names", matched)
    top2.metric("Missed essential names", missed)
    top3.metric("Extra predicted names", extra)

    a, b = st.columns([1.2, 1])
    with a:
        st.subheader("Thông tin câu hỏi")
        st.markdown(f"**Question:** {row.get('question', '')}")
        st.markdown(f"**Question template:** {row.get('question_template', '')}")
        st.markdown(f"**Ground truth answer:** `{stringify(row.get('answer'))}`")
        st.markdown(f"**Model prediction:** `{stringify(row.get('pred'))}`")
        st.markdown(f"**Correct:** {'✅' if row.get('correct') else '❌'}")
        st.markdown(f"**Tool error encountered:** {'⚠️ Yes' if row.get('error') else 'No'}")
        st.markdown(f"**Data availability:** `{row.get('data_availability', '')}`")
        st.markdown(f"**Answer format:** `{row.get('answer_format', '')}`")
        slot_values = row.get("slot_values") or {}
        if slot_values:
            st.markdown("**Slot values**")
            st.json(slot_values, expanded=False)

    with b:
        st.subheader("Chuỗi tool name")
        essential_names = [a.get("name") for a in actions]
        predicted_names = [c.get("name") for c in extract_predicted_tool_calls(messages)]
        st.markdown("**Essential actions**")
        st.code(" → ".join(essential_names) if essential_names else "(none)")
        st.markdown("**Predicted tool calls**")
        st.code(" → ".join(predicted_names) if predicted_names else "(none)")

    tab1, tab2, tab3, tab4 = st.tabs([
        "Essential actions",
        "Predicted tool calls",
        "Raw messages",
        "Graph/report files",
    ])

    with tab1:
        essential_df = build_essential_actions_table(actions)
        st.dataframe(essential_df, width='stretch', hide_index=True, height=420)

    with tab2:
        tool_df = build_tool_call_table(messages)
        st.dataframe(tool_df, width='stretch', hide_index=True, height=420)

    with tab3:
        st.json(messages, expanded=False)

    with tab4:
        report_path = project_root / "graphs" / "outputs" / "reports" / f"{selected_case_id}.yaml"
        msg_path = project_root / "graphs" / "outputs" / "messages" / f"{selected_case_id}.json"
        graph_path = project_root / "graphs" / "outputs" / "graphs" / f"{selected_case_id}.gexf"

        left, right = st.columns(2)
        with left:
            st.markdown(f"**Report file:** `{report_path.name}`")
            if report_path.exists():
                report_df = parse_report_summary(str(report_path))
                if not report_df.empty:
                    st.dataframe(report_df, width='stretch', hide_index=True, height=260)
                report_content = load_yaml_file(str(report_path))
                if report_content is not None:
                    st.download_button(
                        "Tải report YAML",
                        data=report_path.read_text(encoding="utf-8"),
                        file_name=report_path.name,
                        mime="text/yaml",
                    )
                    with st.expander("Xem raw YAML"):
                        st.code(report_path.read_text(encoding="utf-8"), language="yaml")
            else:
                st.info("Case này không có file report YAML trong graphs/outputs/reports.")

        with right:
            st.markdown(f"**Message file:** `{msg_path.name}`")
            if msg_path.exists():
                message_json = load_json_file(str(msg_path))
                st.download_button(
                    "Tải message JSON",
                    data=msg_path.read_text(encoding="utf-8"),
                    file_name=msg_path.name,
                    mime="application/json",
                )
                with st.expander("Xem raw message JSON"):
                    st.json(message_json, expanded=False)
            else:
                st.info("Case này không có file message JSON trong graphs/outputs/messages.")

        st.markdown(f"**Graph file:** `{graph_path.name}`")
        if graph_path.exists():
            st.success("File .gexf tồn tại. Bạn có thể mở file này bằng Gephi để xem graph đầy đủ.")
            st.download_button(
                "Tải graph GEXF",
                data=graph_path.read_text(encoding="utf-8"),
                file_name=graph_path.name,
                mime="application/xml",
            )
        else:
            st.info("Case này không có file .gexf trong graphs/outputs/graphs.")



def render_tool_catalog(project_root: Path) -> None:
    st.header("Danh mục tools")
    tools = load_tool_schema(str(project_root))
    if not tools:
        st.info("Không đọc được tool schema.")
        return
    rows = []
    for name, item in tools.items():
        props = ((item.get("parameters") or {}).get("properties") or {})
        rows.append(
            {
                "tool_name": name,
                "description": item.get("description", ""),
                "parameters": ", ".join(props.keys()),
            }
        )
    tool_df = pd.DataFrame(rows).sort_values("tool_name")
    st.dataframe(tool_df, width='stretch', hide_index=True, height=420)



def render_run_notes() -> None:
    with st.expander("Cách dùng app này", expanded=False):
        st.markdown(
            """
- Đặt file `app.py` trong **root của project** `exploring-meta-level-reasoning-iclr-2026`.
- Chạy bằng lệnh: `streamlit run app.py`
- App này **không cần API key** vì chỉ đọc các file đã có sẵn trong `eval/runs` và `graphs/outputs`.
- Nếu muốn demo nhanh trên lớp, hãy chọn run `Qwen3-32B_answerable-full_all-tools_0-shot.jsonl`.
            """
        )



def main() -> None:
    project_root, selected_run = render_sidebar()
    render_run_notes()
    rows = load_run_file(str(selected_run))
    df = build_overview_df(str(selected_run))

    render_overview(project_root, selected_run, df)
    st.divider()
    render_case_view(project_root, selected_run, df, rows)
    st.divider()
    render_tool_catalog(project_root)


if __name__ == "__main__":
    main()
