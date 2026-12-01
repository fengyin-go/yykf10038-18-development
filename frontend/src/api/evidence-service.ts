import { request } from './client'

export type EvidenceMaterial = {
  材料编号: string
  名称: string
  类型: string
  说明: string
  版本: number
  最近修改人?: string
  最近修改时间?: string
  内容指纹?: string
}

export type EvidencePackage = {
  id: number
  交接号: string
  package_version: number
  clue_id: number
  线索编号: string
  接收单位: string
  出包人: string
  出包时间: string
  status: string
  route_id: number
  route_name: string
  materials: EvidenceMaterial[]
  material_count: number
  snapshot_hash: string
  superseded_by: string | null
  supersedes: string | null
  is_latest: boolean
  download_url: string
  snapshot: {
    线索: Record<string, unknown>
    线路: Record<string, string | number>
    证据材料: EvidenceMaterial[]
    接收方: { 单位: string }
    出包信息: Record<string, unknown>
  }
}

export type SignoffEntry = {
  材料编号: string
  签字: string
  实物: string
  材料名称?: string
  版本?: number
  内容指纹?: string
}

export type Signoff = {
  id: number
  交接号: string
  package_version: number
  snapshot_hash: string
  线索编号: string
  clue_id: number
  纸联编号: string
  签收单位: string
  登记人: string
  登记时间: string
  entries: SignoffEntry[]
  状态: string
  已办理移交: boolean
  is_latest_package: boolean
}

export type Readiness = {
  clue_id: number
  线索编号: string
  最新交接号: string | null
  包版本: number | null
  接收单位: string | null
  移交单位?: string
  可办理移交: boolean
  需整单待补正: boolean
  材料核对: {
    材料编号: string
    材料名称: string
    版本: number
    签字状态: string
    实物状态: string
    来源: string
    原交接号: string
    内容指纹: string
  }[]
  待补正材料: { 材料编号: string; 待补正原因: string }[]
  旧包签回: Signoff[]
  说明: string
}

export type DownloadRecord = {
  id: number
  交接号: string
  package_version: number
  线索编号: string
  接收单位: string
  下载人: string
  下载时间: string
  文件指纹: string
  结果: string
}

type ApiError = { detail?: string }

async function parse<T>(response: Response, fallback: string): Promise<T> {
  const body = (await response.json()) as T & ApiError
  if (!response.ok) throw new Error(body.detail || fallback)
  return body
}

export async function issueEvidencePackage(values: {
  clue_id: number
  receiver_unit: string
  operator?: string
  remark?: string
}): Promise<{ ok: boolean; message: string; package: EvidencePackage }> {
  const response = await request('/api/evidence/packages', {
    method: 'POST',
    body: JSON.stringify(values),
  })
  return parse(response, '证据办理包出具失败')
}

export async function listEvidencePackages(params: {
  clue_id?: number
  route_id?: number
  receiver?: string
  handover_no?: string
  latest_only?: boolean
} = {}): Promise<{ ok: boolean; message: string; packages: EvidencePackage[] }> {
  const query = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') query.set(key, String(value))
  })
  const response = await request(`/api/evidence/packages?${query.toString()}`)
  return parse(response, '证据办理包读取失败')
}

export async function getEvidencePackage(
  handoverNo: string,
): Promise<{ ok: boolean; message: string; package: EvidencePackage }> {
  const response = await request(`/api/evidence/packages/${encodeURIComponent(handoverNo)}`)
  return parse(response, '证据办理包读取失败')
}

export async function downloadEvidencePackage(
  handoverNo: string,
  operator = '',
): Promise<void> {
  const query = operator ? `?operator=${encodeURIComponent(operator)}` : ''
  const response = await request(
    `/api/evidence/packages/${encodeURIComponent(handoverNo)}/download${query}`,
  )
  if (!response.ok) {
    const body = (await response.json().catch(() => ({}))) as ApiError
    throw new Error(body.detail || '离线交接文件下载失败')
  }
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${handoverNo}.txt`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function listDownloadRecords(params: {
  handover_no?: string
  slip_no?: string
  clue_id?: number
} = {}): Promise<{
  ok: boolean
  message: string
  handover_no?: string
  records: DownloadRecord[]
}> {
  const query = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') query.set(key, String(value))
  })
  const response = await request(`/api/evidence/downloads?${query.toString()}`)
  return parse(response, '下载记录读取失败')
}

export async function listSignoffs(params: {
  handover_no?: string
  clue_id?: number
} = {}): Promise<{ ok: boolean; message: string; signoffs: Signoff[] }> {
  const query = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') query.set(key, String(value))
  })
  const response = await request(`/api/evidence/signoffs?${query.toString()}`)
  return parse(response, '签回记录读取失败')
}

export async function registerSignoff(values: {
  handover_no: string
  slip_no: string
  receiver_unit: string
  entries: { material_no: string; signed: boolean; physical: string }[]
  operator?: string
  remark?: string
}): Promise<{ ok: boolean; message: string; duplicate: boolean; signoff: Signoff }> {
  const response = await request('/api/evidence/signoffs', {
    method: 'POST',
    body: JSON.stringify(values),
  })
  return parse(response, '签回登记失败')
}

export async function getClueReadiness(clueId: number): Promise<{
  ok: boolean
  message: string
  readiness: Readiness
}> {
  const response = await request(`/api/evidence/clues/${clueId}/readiness`)
  return parse(response, '移交条件核对失败')
}

export async function reviseEvidenceMaterial(
  materialNo: string,
  values: { clue_id: number; description: string; operator?: string; reason?: string },
): Promise<{ ok: boolean; message: string; material: EvidenceMaterial }> {
  const response = await request(`/api/evidence/materials/${encodeURIComponent(materialNo)}/revise`, {
    method: 'POST',
    body: JSON.stringify(values),
  })
  return parse(response, '材料更正失败')
}

export async function listEvidenceMaterials(clueId: number): Promise<{
  ok: boolean
  message: string
  materials: EvidenceMaterial[]
}> {
  const response = await request(`/api/evidence/materials?clue_id=${clueId}`)
  return parse(response, '取证材料读取失败')
}

export async function getClueDetail(clueId: number): Promise<Record<string, any>> {
  const response = await request(`/api/illegal_clue/${clueId}`)
  return parse(response, '线索详情读取失败')
}

export async function approveClueTransfer(clueId: number): Promise<{
  ok: boolean
  message: string
  entry: Record<string, any> | null
}> {
  const response = await request(`/api/illegal_clue/${clueId}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action: '审核移交' }),
  })
  return parse(response, '审核移交失败')
}
