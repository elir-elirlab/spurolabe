import { existsSync, readFileSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const scriptDir = path.dirname(fileURLToPath(import.meta.url))
const repoRoot = path.resolve(scriptDir, '../..')
const sourcePath = path.join(repoRoot, 'src/spurolabe/dashboard/static/THIRD_PARTY_LICENSES.txt')
const targetPath = path.join(repoRoot, 'THIRD_PARTY_LICENSES.txt')

if (!existsSync(sourcePath)) {
  throw new Error(
    `Generated license file not found: ${sourcePath}. Run 'npm --prefix frontend run build:all' first.`,
  )
}

const content = readFileSync(sourcePath, 'utf-8').replace(/\r\n?/g, '\n')
writeFileSync(targetPath, content, 'utf-8')
console.log(`Synced ${targetPath} from ${sourcePath}`)
