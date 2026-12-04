export interface CronInboxItem {
  session_id: string
  job_id: string
  name: string
  preview: string
  delivered_at: number
  unread: boolean
}

export interface CronInboxPage {
  items: CronInboxItem[]
  has_more: boolean
}
