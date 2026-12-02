"use client";

import { useState } from "react";
import Link from "next/link";
import Image from "next/image";
import { apiClient, getErrorMessage, mediaUrl } from "@/lib/api";
import { useApiQuery } from "@/lib/useApiQuery";
import { ClaimStatus, HandoverOffice, PostImage, PostStatus, PostType, officeLabel } from "@/types/post";

interface Person {
  id: string;
  email: string;
  registration_number: string;
  full_name: string;
  department: string;
  program_year: string;
  hostel?: string;
  phone?: string;
}

interface AdminClaim {
  id: string;
  claimant: Person | null;
  message: string;
  contact_phone: string;
  status: ClaimStatus;
  status_display: string;
  office: HandoverOffice | null;
  admin_note: string;
  handled_by_email: string | null;
  created_at: string;
  resolved_at: string | null;
  post: {
    id: string;
    title: string;
    post_type: PostType;
    category_name: string;
    description: string;
    last_seen_place: string;
    last_seen_time: string;
    hidden_proof: string;
    reward_amount: string;
    custody_location: string;
    handover_office: HandoverOffice | null;
    status: PostStatus;
    author: Person | null;
    images: PostImage[];
  };
}

const TABS = [
  { key: "open", label: "Open" },
  { key: "handed_over", label: "Handed over" },
  { key: "rejected", label: "Rejected" },
  { key: "all", label: "All" },
];

const formatDate = (value: string) =>
  new Date(value).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });

function PersonDetails({ person, phone }: { person: Person | null; phone?: string }) {
  if (!person) return <p className="text-[#6B7280]">Account deleted</p>;
  const extra = [person.department, person.program_year, person.hostel].filter(Boolean).join(" · ");
  return (
    <div className="flex flex-col gap-0.5">
      <span className="font-bold text-[#1C1C1E]">{person.full_name || person.email}</span>
      <span>{person.registration_number}</span>
      <span>{person.email}</span>
      <span>Phone: {phone || person.phone || "not given"}</span>
      {extra && <span>{extra}</span>}
    </div>
  );
}

export default function AdminClaimsPage() {
  const [tab, setTab] = useState("open");
  const [msg, setMsg] = useState("");
  const [actionError, setError] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);
  // Per-claim form state: the office chosen and the note for the claimant
  const [officeChoice, setOfficeChoice] = useState<Record<string, string>>({});
  const [notes, setNotes] = useState<Record<string, string>>({});

  const { data: claimsRes, loading, error: loadError, refresh } = useApiQuery<{ data?: AdminClaim[] }>(
    `/adminpanel/claims/?status=${tab}`,
    "Failed to load claims."
  );
  const { data: officesRes } = useApiQuery<{ data?: HandoverOffice[] }>("/posts/offices/", "Failed to load offices.");
  const claims = claimsRes?.data ?? [];
  const offices = officesRes?.data ?? [];
  const error = actionError || loadError;

  const act = async (claim: AdminClaim, action: "DIRECT" | "HANDED_OVER" | "REJECT") => {
    const office = officeChoice[claim.id] ?? String(claim.office?.id ?? claim.post.handover_office?.id ?? "");
    const note = (notes[claim.id] ?? "").trim();
    if (action === "DIRECT" && !office) {
      setError("Choose the office both people should go to.");
      return;
    }
    if (action === "REJECT" && !note) {
      setError("Write a note telling the claimant why the claim is rejected.");
      return;
    }
    if (action === "HANDED_OVER" && !confirm(`Confirm "${claim.post.title}" was handed over? The report will be resolved and removed from the feed.`)) {
      return;
    }
    setBusyId(claim.id);
    setMsg("");
    setError("");
    try {
      const res = await apiClient<{ message?: string }>(`/adminpanel/claims/${claim.id}/action/`, {
        method: "POST",
        data: { action, office: action === "DIRECT" ? Number(office) : null, note },
      });
      setMsg(res.message || "Claim updated.");
      setNotes((prev) => ({ ...prev, [claim.id]: "" }));
      refresh();
    } catch (err) {
      setError(getErrorMessage(err, "Failed to update the claim."));
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="font-serif text-3xl font-bold text-[#1C1C1E]">Claims</h1>
          <p className="text-sm text-[#6B7280]">
            Students who claimed an item from the feed. Send both people to an administration office; once the office
            hands the item over, mark it handed over to resolve the report.
          </p>
        </div>
        <button
          onClick={refresh}
          disabled={loading}
          className="self-start md:self-auto px-4 py-2 rounded-xl bg-white border border-[#E2DDD2] hover:bg-[#FAF7F2] text-xs font-semibold shadow-sm transition-all cursor-pointer"
        >
          {loading ? "Refreshing..." : "↻ Refresh"}
        </button>
      </div>

      <div className="flex gap-2">
        {TABS.map((t) => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={`px-4 py-2 rounded-xl text-xs font-semibold transition-all cursor-pointer ${
              tab === t.key
                ? "bg-[#1C1C1E] text-white shadow-sm"
                : "bg-white text-[#6B7280] hover:text-[#1C1C1E] border border-[#E2DDD2]"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {msg && (
        <div className="p-4 rounded-2xl bg-[#047857]/10 border border-[#047857]/20 text-[#047857] text-xs font-semibold">
          {msg}
        </div>
      )}
      {error && (
        <div className="p-4 rounded-2xl bg-[#D94F3B]/10 border border-[#D94F3B]/20 text-[#D94F3B] text-xs font-semibold">
          {error}
        </div>
      )}

      {loading && !claimsRes ? (
        <p className="text-xs text-[#6B7280] py-8 text-center">Loading claims...</p>
      ) : claims.length === 0 ? (
        <div className="p-12 rounded-3xl bg-white border border-[#E2DDD2] text-center text-xs text-[#6B7280]">
          No claims here.
        </div>
      ) : (
        claims.map((claim) => {
          const isFound = claim.post.post_type === "FOUND";
          const open = claim.status === "pending" || claim.status === "directed";
          const chosen =
            officeChoice[claim.id] ?? String(claim.office?.id ?? claim.post.handover_office?.id ?? "");
          return (
            <div key={claim.id} className="p-6 rounded-3xl bg-white border border-[#E2DDD2] shadow-sm flex flex-col gap-5">
              <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-2">
                <div>
                  <span
                    className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider text-white inline-block mb-1.5 ${
                      isFound ? "bg-[#047857]" : "bg-[#D94F3B]"
                    }`}
                  >
                    {isFound ? "Found item · claimant says it's theirs" : "Lost item · claimant says they found it"}
                  </span>
                  <h2 className="font-serif text-xl font-bold text-[#1C1C1E]">{claim.post.title}</h2>
                  <span className="text-[11px] text-[#6B7280]">
                    Claimed {formatDate(claim.created_at)} ·{" "}
                    <Link href={`/admin/cases?post=${claim.post.id}`} className="font-semibold text-[#047857] hover:underline">
                      Open case →
                    </Link>
                  </span>
                </div>
                <span className="text-xs font-semibold text-[#1C1C1E]">
                  {claim.status_display}
                  {claim.office && claim.status !== "rejected" && (
                    <span className="block text-[11px] font-normal text-[#6B7280]">{officeLabel(claim.office)}</span>
                  )}
                </span>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs text-[#6B7280]">
                <div className="p-4 rounded-2xl bg-[#FAF7F2] border border-[#E2DDD2] flex flex-col gap-3">
                  <span className="font-bold text-[#1C1C1E] uppercase text-[10px]">
                    Claimant ({isFound ? "says they own it" : "says they found it"})
                  </span>
                  <PersonDetails person={claim.claimant} phone={claim.contact_phone} />
                  <div>
                    <span className="font-bold text-[#1C1C1E] uppercase text-[10px] block mb-1">Their message</span>
                    <p className="text-[#1C1C1E] whitespace-pre-wrap">{claim.message}</p>
                  </div>
                </div>

                <div className="p-4 rounded-2xl bg-[#FAF7F2] border border-[#E2DDD2] flex flex-col gap-3">
                  <span className="font-bold text-[#1C1C1E] uppercase text-[10px]">
                    The {isFound ? "found" : "lost"} report
                  </span>
                  <div className="flex flex-col gap-0.5">
                    <span>Category: {claim.post.category_name}</span>
                    <span>
                      {isFound ? "Found at" : "Last seen at"}: {claim.post.last_seen_place},{" "}
                      {formatDate(claim.post.last_seen_time)}
                    </span>
                    {isFound && claim.post.handover_office && (
                      <span>Finder&apos;s office: {officeLabel(claim.post.handover_office)}</span>
                    )}
                    {!isFound && Number(claim.post.reward_amount) > 0 && <span>Reward: ₹{claim.post.reward_amount}</span>}
                  </div>
                  <p className="text-[#1C1C1E]">{claim.post.description}</p>
                  {claim.post.hidden_proof && (
                    <div>
                      <span className="font-bold text-[#1C1C1E] uppercase text-[10px] block mb-1">
                        Hidden proof (only the owner knows)
                      </span>
                      <p className="text-[#1C1C1E]">{claim.post.hidden_proof}</p>
                    </div>
                  )}
                  {claim.post.images.length > 0 && (
                    <div className="flex gap-2 overflow-x-auto">
                      {claim.post.images.map((img) => (
                        <Image
                          key={img.id}
                          src={mediaUrl(img.image)}
                          alt=""
                          width={64}
                          height={64}
                          unoptimized
                          className="w-16 h-16 object-cover rounded-xl border border-[#E2DDD2]"
                        />
                      ))}
                    </div>
                  )}
                  <div>
                    <span className="font-bold text-[#1C1C1E] uppercase text-[10px] block mb-1">
                      Reported by ({isFound ? "finder" : "owner"})
                    </span>
                    <PersonDetails person={claim.post.author} />
                  </div>
                </div>
              </div>

              {open ? (
                <div className="flex flex-col gap-3 pt-4 border-t border-[#EFEAE0]">
                  <div className="flex flex-col md:flex-row gap-3">
                    <select
                      value={chosen}
                      onChange={(e) => setOfficeChoice((prev) => ({ ...prev, [claim.id]: e.target.value }))}
                      className="md:w-80 px-3 py-2 rounded-xl bg-[#FAF7F2] border border-[#E2DDD2] text-xs cursor-pointer"
                    >
                      <option value="">Choose a handover office...</option>
                      {offices.map((o) => (
                        <option key={o.id} value={o.id}>
                          {officeLabel(o)}
                        </option>
                      ))}
                    </select>
                    <input
                      type="text"
                      placeholder="Note for both people (e.g. come after 2 pm), or the reason for rejecting"
                      value={notes[claim.id] ?? ""}
                      onChange={(e) => setNotes((prev) => ({ ...prev, [claim.id]: e.target.value }))}
                      className="flex-1 px-3 py-2 rounded-xl bg-[#FAF7F2] border border-[#E2DDD2] text-xs"
                    />
                  </div>
                  <div className="flex flex-wrap justify-end gap-2">
                    <button
                      onClick={() => act(claim, "REJECT")}
                      disabled={busyId === claim.id}
                      className="px-3 py-1.5 rounded-xl bg-white border border-[#D94F3B]/40 text-[#D94F3B] hover:bg-[#D94F3B]/10 text-[11px] font-bold transition-all cursor-pointer disabled:opacity-50"
                    >
                      Reject
                    </button>
                    <button
                      onClick={() => act(claim, "DIRECT")}
                      disabled={busyId === claim.id}
                      className="px-3 py-1.5 rounded-xl bg-white border border-[#E2DDD2] hover:bg-[#FAF7F2] text-[11px] font-bold transition-all cursor-pointer disabled:opacity-50"
                    >
                      {claim.status === "directed" ? "Change office" : "Send both to office"}
                    </button>
                    {claim.status === "directed" && (
                      <button
                        onClick={() => act(claim, "HANDED_OVER")}
                        disabled={busyId === claim.id}
                        className="px-3 py-1.5 rounded-xl bg-[#047857] hover:bg-[#10B981] text-white text-[11px] font-bold transition-all cursor-pointer shadow-sm disabled:opacity-50"
                      >
                        Mark handed over
                      </button>
                    )}
                  </div>
                </div>
              ) : (
                <div className="pt-4 border-t border-[#EFEAE0] text-[11px] text-[#6B7280]">
                  {claim.admin_note && <p className="text-[#1C1C1E]">Note: {claim.admin_note}</p>}
                  {claim.resolved_at && (
                    <p>
                      Closed {formatDate(claim.resolved_at)}
                      {claim.handled_by_email ? ` by ${claim.handled_by_email.split("@")[0]}` : ""}
                    </p>
                  )}
                </div>
              )}
            </div>
          );
        })
      )}
    </div>
  );
}
