"use client";

import { useState } from "react";
import { apiClient, getErrorMessage } from "@/lib/api";
import { useApiQuery } from "@/lib/useApiQuery";
import { HandoverOffice } from "@/types/post";

const inputClass = "w-full px-3 py-2 rounded-xl bg-[#FAF7F2] border border-[#E2DDD2] text-xs";
const EMPTY = { name: "", location: "", hours: "", phone: "" };

/** Site Configuration: the administration offices finders hand items in at and owners collect from. */
export default function HandoverOfficesEditor() {
  const { data, loading, error: loadError, refresh } = useApiQuery<{ data?: HandoverOffice[] }>(
    "/adminpanel/offices/",
    "Failed to load handover offices."
  );
  const offices = data?.data ?? [];
  const [editingId, setEditingId] = useState<number | "new" | null>(null);
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [actionError, setError] = useState("");
  const error = actionError || loadError;

  const startEdit = (office: HandoverOffice | null) => {
    setEditingId(office ? office.id : "new");
    setForm(office ? { name: office.name, location: office.location, hours: office.hours, phone: office.phone } : EMPTY);
    setMsg("");
    setError("");
  };

  const run = async (request: () => Promise<unknown>, done: string) => {
    setBusy(true);
    setMsg("");
    setError("");
    try {
      await request();
      setMsg(done);
      setEditingId(null);
      refresh();
    } catch (err) {
      setError(getErrorMessage(err, "Failed to update the office."));
    } finally {
      setBusy(false);
    }
  };

  const save = (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.name.trim()) {
      setError("Give the office a name.");
      return;
    }
    const isNew = editingId === "new";
    run(
      () =>
        apiClient(isNew ? "/adminpanel/offices/" : `/adminpanel/offices/${editingId}/`, {
          method: isNew ? "POST" : "PATCH",
          data: isNew ? { ...form, order: offices.length } : form,
        }),
      isNew ? "Office added." : "Office updated."
    );
  };

  const toggleActive = (office: HandoverOffice) =>
    run(
      () => apiClient(`/adminpanel/offices/${office.id}/`, { method: "PATCH", data: { is_active: !office.is_active } }),
      office.is_active ? `${office.name} is no longer offered.` : `${office.name} is offered again.`
    );

  const renderForm = () => (
    <form onSubmit={save} className="p-4 rounded-2xl bg-white border border-[#047857] flex flex-col gap-2">
      <input
        placeholder="Office name, e.g. Raavi Hostel Office"
        value={form.name}
        onChange={(e) => setForm({ ...form, name: e.target.value })}
        className={inputClass}
      />
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
        <input
          placeholder="Building / room"
          value={form.location}
          onChange={(e) => setForm({ ...form, location: e.target.value })}
          className={inputClass}
        />
        <input
          placeholder="Hours, e.g. Mon–Fri 9 am–5 pm"
          value={form.hours}
          onChange={(e) => setForm({ ...form, hours: e.target.value })}
          className={inputClass}
        />
        <input
          placeholder="Phone"
          value={form.phone}
          onChange={(e) => setForm({ ...form, phone: e.target.value })}
          className={inputClass}
        />
      </div>
      <div className="flex justify-end gap-2">
        <button type="button" onClick={() => setEditingId(null)} className="px-4 py-2 text-xs text-[#6B7280]">
          Cancel
        </button>
        <button
          type="submit"
          disabled={busy}
          className="px-4 py-2 rounded-xl bg-[#047857] hover:bg-[#10B981] text-white text-xs font-bold disabled:opacity-50"
        >
          {busy ? "Saving..." : "Save"}
        </button>
      </div>
    </form>
  );

  return (
    <div className="p-6 sm:p-8 rounded-3xl bg-white border border-[#E2DDD2] shadow-sm flex flex-col gap-4">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="font-serif text-xl font-bold text-[#1C1C1E]">Handover Offices</h2>
          <p className="text-xs text-[#6B7280] mt-1">
            Finders choose one of these on the found-item form, and you send claimants to one for the handover.
          </p>
        </div>
        {editingId === null && (
          <button
            onClick={() => startEdit(null)}
            className="shrink-0 px-4 py-2 rounded-xl bg-white border border-[#E2DDD2] hover:bg-[#FAF7F2] text-xs font-semibold"
          >
            + Add office
          </button>
        )}
      </div>

      {msg && <p className="text-xs font-semibold text-[#047857]">{msg}</p>}
      {error && <p className="text-xs font-semibold text-[#D94F3B]">{error}</p>}
      {editingId === "new" && renderForm()}

      {loading && !data ? (
        <p className="text-xs text-[#6B7280]">Loading offices...</p>
      ) : (
        <div className="flex flex-col divide-y divide-[#EFEAE0]">
          {offices.map((office) =>
            editingId === office.id ? (
              <div key={office.id} className="py-2">
                {renderForm()}
              </div>
            ) : (
              <div key={office.id} className="py-3 flex items-center justify-between gap-4 text-xs">
                <div className={office.is_active ? "" : "opacity-50"}>
                  <span className="font-bold text-[#1C1C1E] block">
                    {office.name}
                    {!office.is_active && <span className="font-normal text-[#6B7280]"> (not offered)</span>}
                  </span>
                  <span className="text-[#6B7280]">
                    {[office.location, office.hours, office.phone].filter(Boolean).join(" · ") || "No details yet"}
                  </span>
                </div>
                <div className="flex gap-3 shrink-0">
                  <button onClick={() => startEdit(office)} className="font-semibold text-[#047857] hover:underline">
                    Edit
                  </button>
                  <button
                    onClick={() => toggleActive(office)}
                    disabled={busy}
                    className="font-semibold text-[#6B7280] hover:text-[#1C1C1E] disabled:opacity-50"
                  >
                    {office.is_active ? "Turn off" : "Turn on"}
                  </button>
                </div>
              </div>
            )
          )}
        </div>
      )}
    </div>
  );
}
