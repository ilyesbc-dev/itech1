import { useState } from "react";
import { useTranslation } from "react-i18next";
import { UserCog, UserPlus } from "lucide-react";
import { api } from "../api";
import { useApp } from "../context";
import { Badge, Card, DataTable, Empty, errMsg, Field, Modal, PageHeader, useAsync, useToast } from "../components/ui";

export default function Users() {
  const { t } = useTranslation();
  const { can } = useApp();
  const toast = useToast();
  const users = useAsync(() => can("admin") ? api.get("/api/users") : Promise.resolve([]), []);
  const [edit, setEdit] = useState<any>(null);
  if (!can("admin")) return <Empty title={t("users.adminOnly")} />;
  const save = async () => {
    const { id, last_login, ...body } = edit;
    if (!body.password) delete body.password;
    try { if (id) await api.put(`/api/users/${id}`, body); else await api.post("/api/users", body); toast("success", t("common.saved")); setEdit(null); users.reload(); }
    catch (e) { toast("error", errMsg(e)); }
  };
  return (
    <div>
      <PageHeader icon={<UserCog className="h-6 w-6" />} title={t("nav.users")} subtitle={t("users.subtitle")}
        actions={<button className="btn-primary" onClick={() => setEdit({ username: "", full_name: "", role: "viewer", password: "", is_active: true })}><UserPlus className="h-4 w-4" />{t("users.add")}</button>} />
      <Card>
        <DataTable rows={users.data || []} onRowClick={(u) => setEdit({ ...u, password: "" })} columns={[
          { key: "username", label: t("auth.username"), render: (u: any) => <b>{u.username}</b> }, { key: "full_name", label: t("common.name") },
          { key: "role", label: t("users.role"), render: (u: any) => <Badge tone={u.role === "admin" ? "red" : u.role === "planner" ? "indigo" : "slate"}>{t(`roles.${u.role}`)}</Badge> },
          { key: "is_active", label: t("common.status"), render: (u: any) => u.is_active ? <Badge tone="green">{t("users.active")}</Badge> : <Badge>{t("users.disabled")}</Badge> },
          { key: "last_login", label: t("users.lastLogin"), render: (u: any) => u.last_login?.replace("T", " ").slice(0, 16) || "–" }]} />
      </Card>
      {edit && (
        <Modal open onClose={() => setEdit(null)} title={edit.id ? t("common.editX", { x: edit.username }) : t("users.add")} footer={<><button className="btn-outline" onClick={() => setEdit(null)}>{t("common.cancel")}</button><button className="btn-primary" onClick={save}>{t("common.save")}</button></>}>
          <div className="space-y-3">
            <Field label={t("auth.username")}><input className="input" value={edit.username} disabled={!!edit.id} onChange={(e) => setEdit({ ...edit, username: e.target.value })} /></Field>
            <Field label={t("common.name")}><input className="input" value={edit.full_name} onChange={(e) => setEdit({ ...edit, full_name: e.target.value })} /></Field>
            <Field label={t("users.role")} hint={t("users.rolesHint")}><select className="input" value={edit.role} onChange={(e) => setEdit({ ...edit, role: e.target.value })}>{["viewer", "planner", "admin"].map((r) => <option key={r} value={r}>{t(`roles.${r}`)}</option>)}</select></Field>
            <Field label={edit.id ? t("users.newPwKeep") : t("auth.password")}><input type="password" className="input" value={edit.password} onChange={(e) => setEdit({ ...edit, password: e.target.value })} /></Field>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={edit.is_active} onChange={(e) => setEdit({ ...edit, is_active: e.target.checked })} />{t("users.active")}</label>
          </div>
        </Modal>
      )}
    </div>
  );
}
