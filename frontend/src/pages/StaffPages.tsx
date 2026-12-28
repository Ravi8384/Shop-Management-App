import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Button, Card, ErrorBox, PageHeader, SelectInput, TextInput } from "../components/ui";
import { DataTable, type Column } from "../components/DataTable";
import { useFetch } from "../hooks/useFetch";
import { api, errorMessage } from "../services/api";
import type { Page } from "../types";

interface EmployeeRow {
  id: string;
  employee_code: string;
  name: string;
  designation: string;
}

const STATUSES = [
  { value: "present", label: "Present" },
  { value: "half_day", label: "Half day" },
  { value: "absent", label: "Absent" },
];

/** Marks attendance for every active employee on one day. Saving again for the same day updates the marks. */
export function AttendancePage() {
  const navigate = useNavigate();
  const [day, setDay] = useState(() => new Date().toISOString().slice(0, 10));
  const employees = useFetch<Page<EmployeeRow>>("/employees", { status: "active", page_size: 100 });
  const [marks, setMarks] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [done, setDone] = useState(false);

  useEffect(() => {
    setMarks({});
  }, [day]);

  async function save() {
    setError(null);
    const rows = employees.data?.items ?? [];
    if (rows.length === 0) {
      setError("There are no active employees to mark.");
      return;
    }
    setSaving(true);
    try {
      await api.post("/attendance", {
        attendance_date: day,
        records: rows.map((e) => ({ employee_id: e.id, status: marks[e.id] ?? "present" })),
      });
      setDone(true);
      setTimeout(() => navigate("/staff"), 700);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <PageHeader
        title="Mark attendance"
        description="Everyone starts as present. Change only those who were absent or on half day."
        actions={<Link to="/staff"><Button variant="secondary">Back</Button></Link>}
      />
      <ErrorBox message={error ?? employees.error} />
      {done && <p className="mb-4 text-sm text-emerald-700">Attendance saved.</p>}
      <Card>
        <div className="mb-4 max-w-xs">
          <label className="label" htmlFor="att-day">Date</label>
          <TextInput id="att-day" type="date" value={day} onChange={(e) => setDay(e.target.value)} />
        </div>
        <DataTable<EmployeeRow>
          rowKey={(e) => e.id}
          loading={employees.loading}
          emptyMessage="No active employees. Add employees first."
          rows={employees.data?.items ?? []}
          columns={[
            { key: "code", header: "Code", render: (e) => e.employee_code },
            { key: "name", header: "Name", render: (e) => e.name },
            {
              key: "status",
              header: "Status",
              render: (e) => (
                <SelectInput
                  aria-label={`Status for ${e.name}`}
                  value={marks[e.id] ?? "present"}
                  onChange={(ev) => setMarks((m) => ({ ...m, [e.id]: ev.target.value }))}
                  options={STATUSES}
                />
              ),
            },
          ] as Column<EmployeeRow>[]}
        />
        <div className="mt-4 flex justify-end">
          <Button disabled={saving || employees.loading} onClick={save}>
            {saving ? "Saving..." : "Save attendance"}
          </Button>
        </div>
      </Card>
    </>
  );
}
