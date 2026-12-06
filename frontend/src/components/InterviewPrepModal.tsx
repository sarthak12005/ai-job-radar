import React, { useEffect, useState } from 'react';
import { ChevronDown, ChevronUp, Copy, X } from 'lucide-react';
import { api } from '../api';
import type { InterviewPrep, Job } from '../types';

interface InterviewPrepModalProps {
  job: Job | null;
  onClose: () => void;
  onCopied: (msg: string) => void;
}

export const InterviewPrepModal: React.FC<InterviewPrepModalProps> = ({
  job,
  onClose,
  onCopied,
}) => {
  const [prep, setPrep] = useState<InterviewPrep | null>(null);
  const [loading, setLoading] = useState(false);
  const [openIndex, setOpenIndex] = useState<number | null>(0);

  useEffect(() => {
    if (!job) return;
    let active = true;
    setLoading(true);
    api
      .getInterviewPrep(job._id)
      .then((data) => {
        if (active) setPrep(data);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [job]);

  if (!job) return null;

  const handleCopyAll = async () => {
    if (!prep) return;
    const text =
      `Interview Prep: ${job.title} at ${job.company}\n\n` +
      `Core Topics: ${(prep.core_topics || []).join(', ')}\n\n` +
      `Architecture Talking Points:\n` +
      (prep.architecture_talking_points || []).map((p) => `- ${p}`).join('\n') +
      `\n\nQuestions:\n` +
      (prep.questions || [])
        .map((q, i) => `${i + 1}. ${q.question}\n   ${q.recommended_answer}`)
        .join('\n\n');
    await navigator.clipboard.writeText(text);
    onCopied('Interview prep notes copied to clipboard');
  };

  return (
    <div
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="prepTitle"
    >
      <div className="animate-sheet-enter bg-[#11141c] border border-[rgba(238,240,245,0.12)] rounded-[16px] max-w-3xl w-full max-h-[90vh] flex flex-col overflow-hidden">
        <div className="px-6 py-4 bg-[#07080d] border-b border-[rgba(238,240,245,0.08)] flex items-center justify-between gap-4">
          <div className="min-w-0">
            <h2 id="prepTitle" className="text-[16px] font-medium text-[#eef0f5] truncate">
              Interview prep: {job.company} — {job.title}
            </h2>
            <p className="text-[12px] text-[#7a8296] mt-0.5">
              Technical focus areas, architecture talking points, and probable questions
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close interview prep"
            className="p-2 rounded-[8px] text-[#a3a9b8] hover:text-[#eef0f5] hover:bg-[#1a1e28] transition-colors"
          >
            <X className="w-4 h-4" strokeWidth={1.5} />
          </button>
        </div>

        <div className="p-6 overflow-y-auto space-y-5">
          {loading ? (
            <div className="py-12 text-center text-[13px] text-[#a3a9b8]">
              Preparing role-specific technical questions...
            </div>
          ) : prep ? (
            <>
              {prep.core_topics?.length ? (
                <div>
                  <div className="text-[12px] text-[#7a8296] mb-2">Core focus areas</div>
                  <div className="flex flex-wrap gap-1.5">
                    {prep.core_topics.map((topic) => (
                      <span
                        key={topic}
                        className="px-2.5 py-1 rounded-[6px] bg-[#1a1e28] border border-[rgba(238,240,245,0.08)] text-[12px] text-[#eef0f5]"
                      >
                        {topic}
                      </span>
                    ))}
                  </div>
                </div>
              ) : null}

              {prep.architecture_talking_points?.length ? (
                <div className="bg-[#0b0d14] border border-[rgba(238,240,245,0.08)] rounded-[12px] p-4">
                  <div className="text-[13px] font-medium text-[#eef0f5] mb-2">
                    Architecture talking points
                  </div>
                  <ul className="space-y-1.5 text-[13px] text-[#a3a9b8] list-disc list-inside">
                    {prep.architecture_talking_points.map((pt, i) => (
                      <li key={i}>{pt}</li>
                    ))}
                  </ul>
                </div>
              ) : null}

              <div className="space-y-2.5">
                <div className="text-[12px] text-[#7a8296]">Probable technical questions</div>
                {(prep.questions || []).map((q, idx) => {
                  const isOpen = openIndex === idx;
                  return (
                    <div
                      key={idx}
                      className="bg-[#0b0d14] border border-[rgba(238,240,245,0.08)] rounded-[12px] overflow-hidden"
                    >
                      <button
                        type="button"
                        onClick={() => setOpenIndex(isOpen ? null : idx)}
                        className="w-full px-4 py-3 flex items-start justify-between gap-3 text-left hover:bg-[#141822] transition-colors"
                      >
                        <div className="flex items-start gap-2.5">
                          <span className="font-mono-tabular text-[12px] text-[#7a8296] mt-0.5">
                            {idx + 1}.
                          </span>
                          <span className="text-[13px] font-medium text-[#eef0f5]">
                            {q.question}
                          </span>
                        </div>
                        {isOpen ? (
                          <ChevronUp className="w-4 h-4 text-[#7a8296] shrink-0" strokeWidth={1.5} />
                        ) : (
                          <ChevronDown
                            className="w-4 h-4 text-[#7a8296] shrink-0"
                            strokeWidth={1.5}
                          />
                        )}
                      </button>

                      {isOpen ? (
                        <div className="px-4 pb-4 pt-1 space-y-2.5 border-t border-[rgba(238,240,245,0.06)]">
                          <p className="text-[12px] text-[#7a8296]">
                            Why asked: {q.rationale}
                          </p>
                          <div className="p-3 rounded-[8px] bg-[#11141c] border border-[rgba(238,240,245,0.08)] text-[13px] text-[#eef0f5] leading-relaxed">
                            {q.recommended_answer}
                          </div>
                        </div>
                      ) : null}
                    </div>
                  );
                })}
              </div>
            </>
          ) : null}
        </div>

        <div className="px-6 py-3.5 bg-[#07080d] border-t border-[rgba(238,240,245,0.08)] flex items-center justify-between">
          <button
            type="button"
            onClick={handleCopyAll}
            className="h-9 px-3 rounded-[8px] bg-[#1a1e28] hover:bg-[#232836] border border-[rgba(238,240,245,0.08)] text-[12px] text-[#eef0f5] inline-flex items-center gap-1.5 transition-colors"
          >
            <Copy className="w-3.5 h-3.5 text-[#a3a9b8]" strokeWidth={1.5} />
            <span>Copy prep sheet</span>
          </button>
          <button
            type="button"
            onClick={onClose}
            className="h-9 px-4 rounded-[8px] bg-[#eef0f5] hover:bg-white text-[#0b0d14] font-medium text-[12px] transition-colors"
          >
            Done
          </button>
        </div>
      </div>
    </div>
  );
};
