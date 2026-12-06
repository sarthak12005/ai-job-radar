import React, { useEffect, useRef, useState } from 'react';
import { Check, FileText, Upload, X } from 'lucide-react';
import { api } from '../api';
import type { ResumesResponse } from '../types';

interface ResumeModalProps {
  open: boolean;
  onClose: () => void;
  onChanged: (activeResume: string, msg: string) => void;
  onError: (msg: string) => void;
}

export const ResumeModal: React.FC<ResumeModalProps> = ({
  open,
  onClose,
  onChanged,
  onError,
}) => {
  const [data, setData] = useState<ResumesResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const load = async () => {
    setLoading(true);
    try {
      const res = await api.getResumes();
      setData(res);
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Unable to load resumes');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (open) load();
  }, [open]);

  if (!open) return null;

  const handleSelect = async (filename: string) => {
    try {
      await api.setActiveResume(filename);
      await load();
      onChanged(filename, `Active resume switched to ${filename}`);
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Failed to switch resume');
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!file.name.toLowerCase().endsWith('.pdf')) {
      onError('Only PDF files are supported');
      return;
    }
    const reader = new FileReader();
    reader.onload = async () => {
      const result = typeof reader.result === 'string' ? reader.result : '';
      if (!result) return;
      setUploading(true);
      try {
        const res = await api.uploadResume(file.name, result, true);
        await load();
        onChanged(res.active_resume, `Uploaded and activated ${res.filename}`);
      } catch (err) {
        onError(err instanceof Error ? err.message : 'Upload failed');
      } finally {
        setUploading(false);
        if (fileRef.current) fileRef.current.value = '';
      }
    };
    reader.readAsDataURL(file);
  };

  return (
    <div
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="resumeModalTitle"
    >
      <div className="animate-sheet-enter bg-[#11141c] border border-[rgba(238,240,245,0.12)] rounded-[16px] max-w-lg w-full max-h-[88vh] flex flex-col overflow-hidden">
        <div className="px-6 py-4 bg-[#07080d] border-b border-[rgba(238,240,245,0.08)] flex items-center justify-between">
          <div>
            <h2 id="resumeModalTitle" className="text-[16px] font-medium text-[#eef0f5]">
              Resume manager
            </h2>
            <p className="text-[12px] text-[#7a8296] mt-0.5">
              Select or upload the PDF attached to recruiter emails and used for matching
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close resume manager"
            className="p-2 rounded-[8px] text-[#a3a9b8] hover:text-[#eef0f5] hover:bg-[#1a1e28] transition-colors"
          >
            <X className="w-4 h-4" strokeWidth={1.5} />
          </button>
        </div>

        <div className="p-6 overflow-y-auto space-y-5">
          {/* Upload control */}
          <div className="flex items-center justify-between gap-3 bg-[#0b0d14] border border-[rgba(238,240,245,0.08)] rounded-[12px] p-4">
            <div>
              <div className="text-[13px] font-medium text-[#eef0f5]">Upload new PDF</div>
              <div className="text-[12px] text-[#7a8296]">Max 5 MB, automatically set active</div>
            </div>
            <input
              ref={fileRef}
              type="file"
              accept="application/pdf"
              onChange={handleFileChange}
              className="hidden"
            />
            <button
              type="button"
              disabled={uploading}
              onClick={() => fileRef.current?.click()}
              className="h-9 px-3.5 rounded-[8px] bg-[#eef0f5] hover:bg-white text-[#0b0d14] font-medium text-[12px] inline-flex items-center gap-1.5 transition-colors disabled:opacity-50"
            >
              <Upload className="w-3.5 h-3.5" strokeWidth={1.5} />
              <span>{uploading ? 'Uploading...' : 'Choose PDF'}</span>
            </button>
          </div>

          {/* Available Resumes */}
          <div className="space-y-2">
            <div className="text-[12px] text-[#7a8296]">Available resumes</div>
            {loading ? (
              <div className="text-[13px] text-[#a3a9b8] py-4">Loading resumes...</div>
            ) : (
              (data?.resumes || []).map((item) => (
                <button
                  key={item.filename}
                  type="button"
                  onClick={() => handleSelect(item.filename)}
                  className={`w-full p-3 rounded-[10px] border flex items-center justify-between gap-3 text-left transition-colors ${
                    item.is_active
                      ? 'bg-[#1a1e28] border-[rgba(76,195,138,0.4)]'
                      : 'bg-[#0b0d14] border-[rgba(238,240,245,0.08)] hover:bg-[#141822]'
                  }`}
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <FileText
                      className={`w-4 h-4 shrink-0 ${
                        item.is_active ? 'text-[#4cc38a]' : 'text-[#7a8296]'
                      }`}
                      strokeWidth={1.5}
                    />
                    <div className="min-w-0">
                      <div className="text-[13px] text-[#eef0f5] font-mono-tabular truncate">
                        {item.filename}
                      </div>
                      <div className="text-[11px] text-[#7a8296] font-mono-tabular">
                        {item.size_kb} KB
                      </div>
                    </div>
                  </div>
                  {item.is_active ? (
                    <span className="inline-flex items-center gap-1 text-[12px] text-[#4cc38a] shrink-0">
                      <Check className="w-3.5 h-3.5" strokeWidth={1.5} />
                      Active
                    </span>
                  ) : (
                    <span className="text-[12px] text-[#7a8296] shrink-0">Use</span>
                  )}
                </button>
              ))
            )}
          </div>

          {/* Parsed Skills */}
          {data?.core_skills?.length ? (
            <div>
              <div className="text-[12px] text-[#7a8296] mb-2">
                Skills parsed from {data.active_resume}
              </div>
              <div className="flex flex-wrap gap-1.5">
                {data.core_skills.map((s) => (
                  <span
                    key={s}
                    className="h-6 px-2 rounded-[6px] bg-[#0b0d14] border border-[rgba(238,240,245,0.08)] text-[12px] text-[#a3a9b8] inline-flex items-center"
                  >
                    {s}
                  </span>
                ))}
              </div>
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
};
