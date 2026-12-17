import React, { useEffect, useState } from "react";
import { UserPlus } from "lucide-react";
import { Layout } from "@/components/Layout";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input, Select, Spinner } from "@/components/ui/primitives";
import { api, User } from "@/lib/api";

export function AdminUsersPage() {
  const [users, setUsers] = useState<User[]>([]);
  const [teams, setTeams] = useState<any[]>([]);
  const [categories, setCategories] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  const [newUser, setNewUser] = useState({ name: "", email: "", password: "", role: "support", department: "IT Support" });

  const load = () => {
    setLoading(true);
    Promise.all([
      api.get("/admin/users"),
      api.get("/admin/teams"),
      api.get("/categories"),
    ])
      .then(([uRes, tRes, cRes]) => {
        setUsers(uRes.data.items || []);
        setTeams(tRes.data.items || []);
        setCategories(cRes.data.items || []);
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const createUser = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.post("/admin/users", newUser);
    setNewUser({ name: "", email: "", password: "", role: "support", department: "IT Support" });
    load();
  };

  const toggleActive = async (u: User) => {
    await api.patch(`/admin/users/${u.id}`, { is_active: !u.is_active });
    load();
  };

  if (loading) {
    return (
      <Layout>
        <Spinner />
      </Layout>
    );
  }

  return (
    <Layout>
      <div className="mb-6">
        <h1 className="text-2xl font-bold tracking-tight">Users, Support Teams &amp; Categories</h1>
        <p className="text-sm text-muted-foreground">Manage enterprise RBAC accounts, specialist queues, and ML ticket categories.</p>
      </div>

      <Card className="mb-6">
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <UserPlus className="h-4 w-4 text-primary" /> Create Account
          </CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={createUser} className="grid gap-3 sm:grid-cols-5">
            <Input placeholder="Full name" value={newUser.name} onChange={(e) => setNewUser({ ...newUser, name: e.target.value })} required />
            <Input type="email" placeholder="Email" value={newUser.email} onChange={(e) => setNewUser({ ...newUser, email: e.target.value })} required />
            <Input type="password" placeholder="Password" value={newUser.password} onChange={(e) => setNewUser({ ...newUser, password: e.target.value })} required minLength={6} />
            <Select value={newUser.role} onChange={(e) => setNewUser({ ...newUser, role: e.target.value })}>
              <option value="employee">Employee</option>
              <option value="support">Support Engineer</option>
              <option value="admin">Administrator</option>
            </Select>
            <Button type="submit">Add User</Button>
          </form>
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2 mb-6">
        <Card>
          <CardHeader><CardTitle>Support Teams ({teams.length})</CardTitle></CardHeader>
          <CardContent className="space-y-2 text-sm">
            {teams.map((t) => (
              <div key={t.id} className="rounded border p-2.5">
                <p className="font-semibold">{t.name}</p>
                <p className="text-xs text-muted-foreground">{t.specialization} · Capacity {t.max_capacity}</p>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Enterprise Ticket Categories ({categories.length})</CardTitle></CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            {categories.map((c) => (
              <Badge key={c.id} variant="info">{c.name}</Badge>
            ))}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader><CardTitle>Directory ({users.length})</CardTitle></CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left text-xs text-muted-foreground">
                  <th className="pb-2">Name</th>
                  <th className="pb-2">Email</th>
                  <th className="pb-2">Role</th>
                  <th className="pb-2">Department</th>
                  <th className="pb-2">Status</th>
                  <th className="pb-2">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {users.map((u) => (
                  <tr key={u.id}>
                    <td className="py-2.5 font-medium">{u.name}</td>
                    <td className="py-2.5 text-muted-foreground">{u.email}</td>
                    <td className="py-2.5"><Badge variant="info" className="capitalize">{u.role}</Badge></td>
                    <td className="py-2.5">{u.department || "—"}</td>
                    <td className="py-2.5"><Badge variant={u.is_active ? "success" : "danger"}>{u.is_active ? "Active" : "Inactive"}</Badge></td>
                    <td className="py-2.5">
                      <Button size="sm" variant="outline" onClick={() => toggleActive(u)}>
                        {u.is_active ? "Deactivate" : "Activate"}
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </Layout>
  );
}
