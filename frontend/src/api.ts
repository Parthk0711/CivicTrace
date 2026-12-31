export type User = { id: number; name: string; email: string; role: 'citizen' | 'officer' | 'supervisor' | 'admin'; department_id: number | null }
export type Department = { id: number; name: string; sla_hours: number; verification_hours: number; escalation_role: string }
export type Category = { id: number; name: string; department_id: number }
export type Catalog = { departments: Department[]; categories: Category[] }
export type Complaint = { latitude:number|null; longitude:number|null; prediction?:{current_photos?:number[]}; id: number; reference: string; title: string; description: string; department: string; category: string; state: string; deadline: number; original_deadline: number; server_time: number; created_at: number; overdue: boolean; escalated_at: number | null; officer: string | null; officer_id: number | null; department_id: number; category_id: number; ward: string; address: string; priority: string; synthetic: boolean }
export type Event = { id: number; action: string; previous: string; state: string; actor_role: string; actor_id: number | null; reason: string; timestamp: number; details: Record<string, unknown>; complaint_id: number }
export type Evidence = { uploaded_at:number|null; id: number; kind: string; resolution_id: number | null; checks: { performed: string[]; passed: string[]; warnings: string[]; recommendation: string; timestamp_available: boolean } }
export type Resolution = { id: number; action: string; remarks: string; decision: string | null; reason: string | null; submitted_at: number }
export type Review = { rating:number; tags:string[]; dimensions:Record<string,number>; comment:string; updated_at:number }
export type Breakdown = { average:number; count:number; satisfied:number }
export type Ratings = Breakdown & {eligible:number; response:number; distribution:number[]; departments:(Breakdown & {name:string})[]; themes:Group[]; months:(Breakdown & {name:string})[]}
export type Detail = Complaint & { verification_end:number|null; feedback: Review|null; timeline: Event[]; resolutions: Resolution[]; evidence: Evidence[]; eligible_officers: { id: number; name: string }[] }
export type Alert = { title: string; value: number; sample: number; threshold: number; action: string; unit: string }
export type Dashboard = { activity:Pick<Event,"complaint_id"|"action"|"state"|"timestamp">[]; satisfaction:Ratings|null; priority_cases:Complaint[]; workload:number; awaiting_feedback:Complaint[]; reviewed:(Complaint & {rating:number})[]; total: number; states: Record<string, number>; overdue: number; escalated: number; recent: Complaint[]; upcoming: Complaint[]; pending: Complaint[]; average_resolution_hours: number | null; verified_rate: number | null; alerts: Alert[] }
export type Notice = { reference:string|null; id: number; complaint_id: number|null; category:string; tone:string; message: string; created_at: number; read: boolean }
export type Group = { name: string; count: number }
export type Summary = { satisfaction:Ratings|null; total: number; open: number; verified: number; supervisor_closed: number; overdue: number; escalated: number; average_resolution_hours: number | null; closed_sample: number; categories: Group[]; wards: Group[]; months: Group[]; includes_synthetic: boolean; minimum_group_size: number; departments: { department: string; count: number; verified: number; verification_rate: number; sla_sample: number; sla_compliance: number | null }[] }

export async function api<T>(path: string, init: RequestInit = {}, token = sessionStorage.getItem('ct-token')): Promise<T> {
  const headers = new Headers(init.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  if (init.body && !(init.body instanceof FormData)) headers.set('Content-Type', 'application/json')
  const response = await fetch('/api' + path, { ...init, headers })
  const payload = await response.json().catch(() => null)
  if (!response.ok) throw new Error(typeof payload?.detail === 'string' ? payload.detail : 'The request could not be completed.')
  return payload as T
}
export function multipart(payload: object, files: File[] = []) {
  const body = new FormData()
  body.append('payload', JSON.stringify(payload))
  files.forEach(file => body.append('photos', file))
  return body
}
export const date = (time: number) => new Date(time * 1000).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
export const states = ['Submitted', 'Assigned', 'In Progress', 'Awaiting Citizen Verification', 'Citizen Verified', 'Disputed', 'Reopened', 'Supervisor Closed', 'Resolution review', 'Withdrawn']
export const percent = (value: number | null) => value == null ? '—' : `${Math.round(value * 100)}%`
export function remaining(deadline: number, timestamp: number) {
  const delta = deadline - timestamp
  if (delta <= 0) return 'Deadline passed'
  const days = Math.floor(delta / 86400)
  const hours = Math.floor(delta % 86400 / 3600)
  const minutes = Math.floor(delta % 3600 / 60)
  return days ? `${days}d ${hours}h remaining` : `${hours}h ${minutes}m remaining`
}
