/**
 * CSV import page (W-10).
 *
 * Upload CSV → preview validation → confirm import.
 */

import { useState, useRef } from "react";
import { useNavigate } from "react-router-dom";
import api from "../../lib/api";

interface CsvPreview {
  total_rows: number;
  valid_rows: number;
  invalid_rows: number;
  duplicate_rows: number;
  errors: { row: number; message: string }[];
  preview: Record<string, string>[];
}

interface CsvResult {
  imported: number;
  skipped: number;
  errors: string[];
}

export default function ImportCsvPage() {
  const navigate = useNavigate();
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<CsvPreview | null>(null);
  const [result, setResult] = useState<CsvResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handlePreview() {
    if (!file) return;
    setLoading(true);
    setError(null);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const response = await api.post<CsvPreview>("/admin/employees/import/preview", formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setPreview(response.data);
    } catch (err) {
      const detail =
        (err as { response?: { data?: { detail?: string } } }).response?.data?.detail ||
        "Could not preview file. Please check the CSV format.";
      setError(detail);
    } finally {
      setLoading(false);
    }
  }

  async function handleConfirm() {
    if (!file) return;
    setLoading(true);
    setError(null);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const response = await api.post<CsvResult>("/admin/employees/import/confirm", formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setResult(response.data);
    } catch (err) {
      const detail =
        (err as { response?: { data?: { detail?: string } } }).response?.data?.detail ||
        "Import failed. Please try again.";
      setError(detail);
    } finally {
      setLoading(false);
    }
  }

  if (result) {
    return (
      <div className="mx-auto max-w-xl space-y-6">
        <div className="rounded-card border border-border bg-surface p-6 text-center">
          <span className="material-symbols-outlined text-[48px] text-risk-low">check_circle</span>
          <h1 className="mt-4 text-xl font-semibold text-navy">Import complete</h1>
          <p className="mt-2 text-sm text-on-surface-variant">
            {result.imported} employees imported · {result.skipped} skipped
          </p>
          {result.errors.length > 0 && (
            <div className="mt-4 rounded-card bg-error-container p-3 text-left text-sm text-on-error-container">
              {result.errors.map((e, i) => (
                <div key={i}>{e}</div>
              ))}
            </div>
          )}
          <button
            onClick={() => navigate("/admin/employees")}
            className="mt-6 rounded-card bg-navy px-5 py-2.5 text-sm font-medium text-white hover:bg-navy-light"
          >
            View employees
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-xl space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-semibold text-navy">Import employees from CSV</h1>
        <p className="mt-1 text-sm text-on-surface-variant">
          Upload a CSV file with columns: name, email, department, job_title
        </p>
      </div>

      {error && (
        <div className="rounded-card border border-error-container bg-error-container p-4 text-sm text-on-error-container">
          {error}
        </div>
      )}

      {/* Upload area */}
      <div className="rounded-card border border-border bg-surface p-6">
        <div
          onClick={() => fileRef.current?.click()}
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            const f = e.dataTransfer.files[0];
            if (f?.name.endsWith(".csv")) {
              setFile(f);
              setPreview(null);
            }
          }}
          className="flex cursor-pointer flex-col items-center justify-center rounded-card border-2 border-dashed border-border py-10 hover:border-navy"
        >
          <span className="material-symbols-outlined text-[40px] text-outline">upload_file</span>
          <p className="mt-3 text-sm font-medium text-on-surface">
            {file ? file.name : "Drop CSV file here or click to browse"}
          </p>
          <p className="mt-1 text-xs text-on-surface-variant">CSV only, max 5 MB</p>
        </div>
        <input
          ref={fileRef}
          type="file"
          accept=".csv"
          className="hidden"
          onChange={(e) => {
            setFile(e.target.files?.[0] ?? null);
            setPreview(null);
          }}
        />
      </div>

      {/* Preview */}
      {preview && (
        <div className="rounded-card border border-border bg-surface p-6">
          <h2 className="font-medium text-on-surface">Preview</h2>
          <div className="mt-3 grid grid-cols-4 gap-4 text-center">
            <div className="rounded-card bg-canvas p-3">
              <div className="text-lg font-semibold text-navy">{preview.total_rows}</div>
              <div className="text-xs text-on-surface-variant">Total rows</div>
            </div>
            <div className="rounded-card bg-risk-low-container p-3">
              <div className="text-lg font-semibold text-risk-low">{preview.valid_rows}</div>
              <div className="text-xs text-risk-low">Valid</div>
            </div>
            <div className="rounded-card bg-tertiary-container p-3">
              <div className="text-lg font-semibold text-tertiary">{preview.duplicate_rows}</div>
              <div className="text-xs text-tertiary">Duplicates</div>
            </div>
            <div className="rounded-card bg-error-container p-3">
              <div className="text-lg font-semibold text-on-error-container">{preview.invalid_rows}</div>
              <div className="text-xs text-on-error-container">Invalid</div>
            </div>
          </div>

          {preview.errors.length > 0 && (
            <div className="mt-4 max-h-40 overflow-y-auto rounded-card bg-error-container p-3 text-sm text-on-error-container">
              {preview.errors.slice(0, 10).map((e, i) => (
                <div key={i}>
                  Row {e.row}: {e.message}
                </div>
              ))}
              {preview.errors.length > 10 && (
                <div className="mt-1 font-medium">…and {preview.errors.length - 10} more</div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Actions */}
      <div className="flex justify-between">
        <button
          onClick={() => navigate("/admin/employees")}
          className="rounded-card border border-border px-5 py-2.5 text-sm font-medium text-on-surface-variant hover:bg-canvas"
        >
          Cancel
        </button>
        <div className="flex gap-3">
          {file && !preview && (
            <button
              onClick={handlePreview}
              disabled={loading}
              className="rounded-card border border-navy px-5 py-2.5 text-sm font-medium text-navy hover:bg-primary-container disabled:opacity-50"
            >
              {loading ? "Previewing…" : "Preview"}
            </button>
          )}
          {preview && preview.valid_rows > 0 && (
            <button
              onClick={handleConfirm}
              disabled={loading}
              className="rounded-card bg-navy px-5 py-2.5 text-sm font-medium text-white hover:bg-navy-light disabled:opacity-50"
            >
              {loading ? "Importing…" : `Import ${preview.valid_rows} employees`}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}