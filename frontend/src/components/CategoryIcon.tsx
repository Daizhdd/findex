import {
  Archive,
  Box,
  Code2,
  File,
  FileText,
  Film,
  FolderGit2,
  Image as ImageIcon,
  Music,
  Package,
} from 'lucide-react'

interface Props {
  category: string
  className?: string
}

export function CategoryIcon({ category, className = 'w-4 h-4' }: Props) {
  switch (category) {
    case 'project':
      return <FolderGit2 className={className} />
    case 'image':
      return <ImageIcon className={className} />
    case 'document':
      return <FileText className={className} />
    case 'design':
      return <Box className={className} />
    case 'code':
      return <Code2 className={className} />
    case 'video':
      return <Film className={className} />
    case 'audio':
      return <Music className={className} />
    case 'archive':
      return <Archive className={className} />
    case 'installer':
      return <Package className={className} />
    default:
      return <File className={className} />
  }
}
