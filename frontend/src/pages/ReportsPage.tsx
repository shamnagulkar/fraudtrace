import { Card } from '../components/ui'

/** S5 Reports: placeholder until M8 adds PDF reports (sections, NOT REVIEWED banner, SHA-256). */
export default function ReportsPage() {
  return (
    <Card title="Reports">
      <div className="space-y-2 text-slate-600">
        <p>Evidence reports (PDF) are generated from a case's trace run. Each report will list when it was created, the trace run it is based on, whether a decision had been recorded (otherwise it is marked NOT REVIEWED), and its SHA-256 fingerprint.</p>
        <p className="text-slate-400">Report generation is not available yet in this version.</p>
      </div>
    </Card>
  )
}
