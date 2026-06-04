import streamlit as st
import json
import fitz
from extractor import extract_data_from_text, load_expected_schema

st.set_page_config(page_title="PDF Extractor", layout="wide")

st.title("📄 Iterative PDF Data Extractor")

# Initialize session states
if "extracted_data" not in st.session_state:
    st.session_state.extracted_data = None
if "extracted_references" not in st.session_state:
    st.session_state.extracted_references = {}
if "thinking_history" not in st.session_state:
    st.session_state.thinking_history = []
if "is_extracted" not in st.session_state:
    st.session_state.is_extracted = False

# Layout columns
col1, col2 = st.columns([3, 2])

with col1:
    uploaded_files = st.file_uploader("Upload PDF Files", type=["pdf"], accept_multiple_files=True)
    uploaded_gt_file = st.file_uploader("Upload Ground Truth File", type=["txt"])
    
    # Model Selection
    model_options = {
        "MiniMax M3": "minimax/minimax-m3",
        "Gemma 4": "gemma4"
    }
    selected_model_label = st.selectbox(
        "Select Model",
        options=list(model_options.keys()),
        index=0
    )
    selected_model = model_options[selected_model_label]
    
    extract_clicked = st.button("Extract Data", disabled=not uploaded_files)

# Render history on the right sidebar (col2)
with col2:
    st.subheader("💡 Thinking Process")
    history_placeholder = st.empty()
    current_thinking_placeholder = st.empty()

def render_history():
    with history_placeholder.container():
        for item in st.session_state.thinking_history:
            with st.expander(f"Thinking Process for {item['file_name']}", expanded=True):
                st.write(item['thinking_steps'])

# Display initial or previously loaded history
render_history()

def show_final_results():
    import os
    tab1, tab2 = st.tabs(["📋 Extracted JSON", "📊 Ground Truth Comparison"])
    
    with tab1:
        st.write("### Extracted Data")
        st.json({"data": st.session_state.extracted_data, "references": st.session_state.extracted_references})
        
        # Download Button
        final_json_str = json.dumps({"data": st.session_state.extracted_data, "references": st.session_state.extracted_references}, indent=2)
        st.download_button(
            label="Download Final JSON",
            data=final_json_str,
            file_name="final_extracted_data.json",
            mime="application/json",
            key="download_json_btn"
        )
        
    with tab2:
        gt_data = None
        gt_source_name = "test.txt"
        if uploaded_gt_file is not None:
            gt_source_name = uploaded_gt_file.name
            st.write(f"### Comparison with Ground Truth (`{gt_source_name}` - Uploaded)")
            try:
                gt_content = uploaded_gt_file.getvalue().decode("utf-8")
                gt_data = json.loads(gt_content)
            except Exception as e:
                st.error(f"Error parsing uploaded ground truth file: {e}")
        else:
            st.write("### Comparison with Ground Truth (`docs/test.txt`)")
            test_txt_path = "docs/test.txt"
            if not os.path.exists(test_txt_path):
                st.warning(f"Ground truth file not found at `{test_txt_path}`. Please upload a ground truth file or make sure it exists to run the comparison.")
            else:
                try:
                    with open(test_txt_path, "r") as f:
                        gt_data = json.load(f)
                except Exception as e:
                    st.error(f"Error loading ground truth JSON: {e}")
            
        if gt_data:
                # Import normalize_value logic from compare.py
                try:
                    from compare import normalize_value
                except ImportError:
                    # Fallback in case import fails
                    def normalize_value(val):
                        if val is None:
                            return None
                        if isinstance(val, bool):
                            return val
                        if isinstance(val, (int, float)):
                            return float(val)
                        if isinstance(val, str):
                            val_str = val.strip()
                            if val_str.lower() in ("null", "none", ""):
                                return None
                            if val_str.lower() == "true" or val_str == "1":
                                return True
                            if val_str.lower() == "false" or val_str == "0":
                                return False
                            cleaned = val_str.replace('$', '').replace(',', '').strip()
                            try:
                                return float(cleaned)
                            except ValueError:
                                pass
                            return val_str.lower()
                        return val

                # Load output format schema keys
                schema_keys = []
                try:
                    with open("output_format.json", "r") as f:
                        schema_keys = list(json.load(f).keys())
                except Exception:
                    pass
                
                extracted_data = st.session_state.extracted_data
                
                # Compute union of keys
                all_keys = list(schema_keys) if schema_keys else []
                for key in set(list(gt_data.keys()) + list(extracted_data.keys())):
                    if key not in all_keys:
                        all_keys.append(key)
                        
                comparison_records = []
                exact_matches = 0
                semantic_matches = 0
                mismatches = 0
                missing_extracted = 0
                missing_gt = 0
                both_null = 0
                
                for key in all_keys:
                    gt_val = gt_data.get(key)
                    ext_val = extracted_data.get(key)
                    
                    gt_norm = normalize_value(gt_val)
                    ext_norm = normalize_value(ext_val)
                    
                    if gt_val == ext_val:
                        if gt_val is None:
                            status = "Both Null"
                            status_class = "both-null"
                            status_label = "⚪ Both Null"
                            both_null += 1
                        else:
                            status = "Exact Match"
                            status_class = "exact-match"
                            status_label = "✅ Exact Match"
                            exact_matches += 1
                    elif gt_norm == ext_norm:
                        if gt_norm is None:
                            status = "Both Null (Semantic)"
                            status_class = "both-null"
                            status_label = "⚪ Both Null"
                            both_null += 1
                        else:
                            status = "Semantic Match"
                            status_class = "semantic-match"
                            status_label = "💚 Semantic Match"
                            semantic_matches += 1
                    else:
                        if gt_norm is None and ext_norm is not None:
                            status = "Missing in GT"
                            status_class = "missing-gt"
                            status_label = "➕ Extra in Extracted"
                            missing_gt += 1
                        elif gt_norm is not None and ext_norm is None:
                            status = "Missing in Extracted"
                            status_class = "missing-extracted"
                            status_label = "🔍 Missing"
                            missing_extracted += 1
                        else:
                            status = "Mismatch"
                            status_class = "mismatch"
                            status_label = "❌ Mismatch"
                            mismatches += 1
                            
                    comparison_records.append({
                        "key": key,
                        "gt": gt_val,
                        "ext": ext_val,
                        "status": status,
                        "status_class": status_class,
                        "status_label": status_label
                    })

                total_fields = len(all_keys)
                matches = exact_matches + semantic_matches
                match_rate = (matches + both_null) / total_fields * 100 if total_fields else 0
                
                # Render Metrics Dashboard
                st.markdown("""<style>
.metric-card {
    background: rgba(255, 255, 255, 0.75);
    border: 1px solid rgba(226, 232, 240, 0.8);
    border-radius: 10px;
    padding: 15px;
    text-align: center;
    box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05);
}
.metric-title {
    font-size: 0.85rem;
    text-transform: uppercase;
    color: #64748b;
    font-weight: 600;
    margin-bottom: 5px;
    letter-spacing: 0.05em;
}
.metric-value {
    font-size: 1.6rem;
    font-weight: 700;
    color: #0f172a;
}
.metric-subtext {
    font-size: 0.75rem;
    color: #94a3b8;
    margin-top: 3px;
}
</style>""", unsafe_allow_html=True)
                
                mc1, mc2, mc3, mc4 = st.columns(4)
                with mc1:
                    st.markdown(f'<div class="metric-card"><div class="metric-title">Schema Fields</div><div class="metric-value">{total_fields}</div><div class="metric-subtext">Total fields defined</div></div>', unsafe_allow_html=True)
                with mc2:
                    st.markdown(f'<div class="metric-card"><div class="metric-title">Matches</div><div class="metric-value" style="color: #16a34a;">{matches}</div><div class="metric-subtext">{exact_matches} exact, {semantic_matches} sem.</div></div>', unsafe_allow_html=True)
                with mc3:
                    st.markdown(f'<div class="metric-card"><div class="metric-title">Mismatches / Missing</div><div class="metric-value" style="color: #dc2626;">{mismatches + missing_extracted}</div><div class="metric-subtext">{mismatches} mism., {missing_extracted} missing</div></div>', unsafe_allow_html=True)
                with mc4:
                    st.markdown(f'<div class="metric-card"><div class="metric-title">Accuracy Rate</div><div class="metric-value" style="color: #2563eb;">{match_rate:.1f}%</div><div class="metric-subtext">Matches + Nulls / Total</div></div>', unsafe_allow_html=True)

                st.write("")
                st.write("")
                
                # Filter Selectbox
                filter_status = st.selectbox(
                    "Filter Results by Status",
                    options=["All Fields", "Mismatches & Missing Only", "Matches Only", "Both Null Only"],
                    key="filter_status_select"
                )
                
                filtered_records = []
                for r in comparison_records:
                    if filter_status == "All Fields":
                        filtered_records.append(r)
                    elif filter_status == "Mismatches & Missing Only":
                        if r["status"] in ("Mismatch", "Missing in GT", "Missing in Extracted"):
                            filtered_records.append(r)
                    elif filter_status == "Matches Only":
                        if r["status"] in ("Exact Match", "Semantic Match"):
                            filtered_records.append(r)
                    elif filter_status == "Both Null Only":
                        if r["status"] in ("Both Null", "Both Null (Semantic)"):
                            filtered_records.append(r)

                st.markdown("""<style>
.comparison-table {
    width: 100%;
    border-collapse: collapse;
    margin: 1rem 0;
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    font-size: 0.95rem;
    color: #1e293b;
    background: rgba(255, 255, 255, 0.85);
    backdrop-filter: blur(8px);
    border-radius: 12px;
    overflow: hidden;
    box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05), 0 2px 4px -2px rgba(0, 0, 0, 0.05);
}
.comparison-table th {
    background-color: #0f172a;
    color: #f8fafc;
    text-align: left;
    padding: 12px 16px;
    font-weight: 600;
    text-transform: uppercase;
    font-size: 0.8rem;
    letter-spacing: 0.05em;
}
.comparison-table tr {
    border-bottom: 1px solid #e2e8f0;
    transition: background-color 0.2s ease;
}
.comparison-table tr:hover {
    background-color: #f8fafc;
}
.comparison-table td {
    padding: 12px 16px;
    vertical-align: middle;
}
.field-name {
    font-weight: 600;
    color: #0f172a;
}
.val-text {
    font-family: 'Courier New', Courier, monospace;
    font-size: 0.9rem;
    word-break: break-all;
}
.badge {
    display: inline-block;
    padding: 4px 8px;
    border-radius: 6px;
    font-size: 0.75rem;
    font-weight: 700;
    text-transform: uppercase;
}
.badge-exact-match {
    background-color: #dcfce7;
    color: #15803d;
}
.badge-semantic-match {
    background-color: #ecfdf5;
    color: #065f46;
}
.badge-mismatch {
    background-color: #fee2e2;
    color: #b91c1c;
}
.badge-missing-gt {
    background-color: #fef3c7;
    color: #d97706;
}
.badge-missing-extracted {
    background-color: #ffedd5;
    color: #c2410c;
}
.badge-both-null {
    background-color: #f1f5f9;
    color: #64748b;
}
</style>""", unsafe_allow_html=True)

                if filtered_records:
                    html_lines = [
                        '<table class="comparison-table">',
                        f'<thead><tr><th>Field Name</th><th>Ground Truth ({gt_source_name})</th><th>Extracted Value</th><th>Status</th></tr></thead>',
                        '<tbody>'
                    ]
                    for r in filtered_records:
                        gt_display = f'<span class="val-text">{r["gt"]}</span>' if r["gt"] is not None else '<span class="val-text" style="color: #94a3b8;">null</span>'
                        ext_display = f'<span class="val-text">{r["ext"]}</span>' if r["ext"] is not None else '<span class="val-text" style="color: #94a3b8;">null</span>'
                        html_lines.append(
                            f'<tr><td class="field-name">{r["key"]}</td><td>{gt_display}</td><td>{ext_display}</td><td><span class="badge badge-{r["status_class"]}">{r["status_label"]}</span></td></tr>'
                        )
                    html_lines.append('</tbody></table>')
                    st.markdown("".join(html_lines), unsafe_allow_html=True)
                else:
                    st.info("No fields match the selected status filter.")

if extract_clicked:
    # Reset state for a new extraction run
    st.session_state.extracted_data = load_expected_schema()
    st.session_state.extracted_references = {}
    st.session_state.thinking_history = []
    st.session_state.is_extracted = True
    render_history()  # Clear UI history
    
    with col1:
        st.write(f"### Starting Extraction for {len(uploaded_files)} file(s)...")
        status_text = st.empty()
        progress_bar = st.progress(0)
        json_display = st.empty()
        
        # Display initial empty state
        json_display.json({"data": st.session_state.extracted_data, "references": st.session_state.extracted_references})
        
        for idx, file in enumerate(uploaded_files):
            status_text.info(f"Processing **{file.name}** ({idx + 1}/{len(uploaded_files)})...")
            
            # Extract text
            file_bytes = file.read()
            doc = fitz.open(stream=file_bytes, filetype="pdf")
            
            full_text = f"\n\n=== DOCUMENT: {file.name} ===\n"
            for page_num in range(len(doc)):
                page = doc.load_page(page_num)
                full_text += f"\n--- PAGE {page_num + 1} ---\n{page.get_text()}"
                
            status_text.warning(f"Running inference on **{file.name}** with {selected_model_label}...")
            
            # Stream the thinking steps
            raw_response = ""
            with current_thinking_placeholder.container():
                st.markdown(f"**Thinking Process for {file.name}:**")
                current_thinking_code = st.empty()
                
            for chunk in extract_data_from_text(full_text, st.session_state.extracted_data, st.session_state.extracted_references, model_name=selected_model):
                raw_response += chunk
                current_thinking_code.code(raw_response, language="json")
                
            # Clean and parse JSON
            cleaned_content = raw_response.strip()
            if cleaned_content.startswith("```json"):
                cleaned_content = cleaned_content[7:]
            elif cleaned_content.startswith("```"):
                cleaned_content = cleaned_content[3:]
            if cleaned_content.endswith("```"):
                cleaned_content = cleaned_content[:-3]
            cleaned_content = cleaned_content.strip()
            
            try:
                result = json.loads(cleaned_content)
                st.session_state.extracted_data = result.get("data", st.session_state.extracted_data)
                st.session_state.extracted_references = result.get("references", st.session_state.extracted_references)
                
                # Update display
                json_display.json({"data": st.session_state.extracted_data, "references": st.session_state.extracted_references})
                
                # Save thinking step to history
                thinking_steps = result.get("thinking_steps", "No thinking steps provided.")
                st.session_state.thinking_history.append({
                    "file_name": file.name,
                    "thinking_steps": thinking_steps
                })
                
                # Render history with the new item
                render_history()
                
            except Exception as e:
                st.error(f"Error parsing JSON from {file.name}: {e}")
                st.code(raw_response)
                
            # Clear current streaming UI elements
            current_thinking_placeholder.empty()
            progress_bar.progress((idx + 1) / len(uploaded_files))
            
        status_text.success("🎉 All documents processed successfully!")
        
        # Automatically save final extracted data to docs folder
        try:
            import os
            os.makedirs("docs", exist_ok=True)
            final_json_path = os.path.join("docs", "final_extracted_data.json")
            final_output = {
                "data": st.session_state.extracted_data,
                "references": st.session_state.extracted_references
            }
            with open(final_json_path, "w") as f:
                json.dump(final_output, f, indent=2)
            st.success(f"💾 Extracted data automatically saved to `{final_json_path}`")
        except Exception as save_err:
            st.error(f"⚠️ Failed to automatically save JSON: {save_err}")
            
        show_final_results()

# Display final results if extraction has run and we are not currently running a new extraction
if st.session_state.is_extracted and not extract_clicked:
    with col1:
        show_final_results()

