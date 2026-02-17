import { useState, useMemo, useCallback } from 'react'
import { MessageSquare, Plus, ChevronRight, ThumbsUp, Clock, User, Pin, Hash } from 'lucide-react'
import { cn, timeAgo } from '@/lib/utils'
import { useCommunityPosts, useAddCommunityPost, useUpdateCommunityPost, ForumPost, ForumReply, ForumCategory } from '@/store'

// ─── Categories ─────────────────────────────────────────────

const CATEGORIES: { id: ForumCategory; label: string; description: string; color: string; icon: string }[] = [
  { id: 'general', label: 'General', description: 'Conversación abierta, dudas, y debate de mercado', color: 'text-info', icon: '💬' },
  { id: 'mejoras', label: 'Mejoras del Sistema', description: 'Sugerencias, bugs y peticiones de features', color: 'text-warning', icon: '🔧' },
  { id: 'capital', label: 'Capital + Social', description: 'Gestión de capital, psicología de trading y networking', color: 'text-accent', icon: '💰' },
]

// ─── Component ──────────────────────────────────────────────

export function CommunityPage() {
  // L4: Posts now persisted in Zustand store — survive navigation
  const posts = useCommunityPosts()
  const addCommunityPost = useAddCommunityPost()
  const updateCommunityPost = useUpdateCommunityPost()
  const [activeCategory, setActiveCategory] = useState<ForumCategory | 'all'>('all')
  const [selectedPost, setSelectedPost] = useState<ForumPost | null>(null)
  const [showNewPost, setShowNewPost] = useState(false)
  const [newPostTitle, setNewPostTitle] = useState('')
  const [newPostContent, setNewPostContent] = useState('')
  const [newPostCategory, setNewPostCategory] = useState<ForumCategory>('general')
  const [replyText, setReplyText] = useState('')

  // Create a new post
  const handleCreatePost = useCallback(() => {
    if (!newPostTitle.trim() || !newPostContent.trim()) return
    const newPost: ForumPost = {
      id: String(Date.now()),
      author: 'Tú',
      title: newPostTitle.trim(),
      content: newPostContent.trim(),
      category: newPostCategory,
      replies: [],
      likes: 0,
      pinned: false,
      timestamp: new Date().toISOString(),
    }
    addCommunityPost(newPost)
    setNewPostTitle('')
    setNewPostContent('')
    setShowNewPost(false)
  }, [newPostTitle, newPostContent, newPostCategory, addCommunityPost])

  // Add a reply to the currently selected post
  const handleReply = useCallback(() => {
    if (!replyText.trim() || !selectedPost) return
    const reply: ForumReply = {
      id: String(Date.now()),
      author: 'Tú',
      content: replyText.trim(),
      likes: 0,
      timestamp: new Date().toISOString(),
    }
    const updated = { ...selectedPost, replies: [...selectedPost.replies, reply] }
    updateCommunityPost(updated)
    setSelectedPost(updated)
    setReplyText('')
  }, [replyText, selectedPost, updateCommunityPost])

  // Like a post
  const handleLikePost = useCallback((postId: string) => {
    const post = posts.find(p => p.id === postId)
    if (post) updateCommunityPost({ ...post, likes: post.likes + 1 })
  }, [posts, updateCommunityPost])

  const filteredPosts = useMemo(() => {
    const filtered = activeCategory === 'all' ? posts : posts.filter(p => p.category === activeCategory)
    return [...filtered].sort((a, b) => {
      if (a.pinned && !b.pinned) return -1
      if (!a.pinned && b.pinned) return 1
      return new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime()
    })
  }, [activeCategory, posts])

  const categoryStats = useMemo(() => {
    const stats: Record<string, { posts: number; replies: number }> = {}
    for (const cat of CATEGORIES) {
      const catPosts = posts.filter(p => p.category === cat.id)
      stats[cat.id] = {
        posts: catPosts.length,
        replies: catPosts.reduce((sum, p) => sum + p.replies.length, 0),
      }
    }
    return stats
  }, [posts])

  // ─── Post detail view ──────────────────────────
  if (selectedPost) {
    return (
      <div className="h-full flex flex-col p-3 gap-3">
        {/* Back button + header */}
        <div className="flex items-center gap-3 shrink-0">
          <button onClick={() => setSelectedPost(null)} className="btn-ghost text-xs">
            ← Volver
          </button>
          <div className="flex items-center gap-2">
            {selectedPost.pinned && <Pin size={12} className="text-accent" />}
            <span className={cn('text-xs', CATEGORIES.find(c => c.id === selectedPost.category)?.color)}>
              {CATEGORIES.find(c => c.id === selectedPost.category)?.label}
            </span>
          </div>
        </div>

        {/* Post content */}
        <div className="panel flex-1 overflow-auto">
          <div className="p-5 border-b border-border">
            <h2 className="text-lg font-bold text-white mb-2">{selectedPost.title}</h2>
            <div className="flex items-center gap-3 text-xs text-gray-500 mb-4">
              <span className="flex items-center gap-1"><User size={11} /> {selectedPost.author}</span>
              <span className="flex items-center gap-1"><Clock size={11} /> {timeAgo(selectedPost.timestamp)}</span>
              <span className="flex items-center gap-1"><ThumbsUp size={11} /> {selectedPost.likes}</span>
            </div>
            <p className="text-sm text-gray-300 leading-relaxed whitespace-pre-line">{selectedPost.content}</p>
          </div>

          {/* Replies */}
          <div className="p-5">
            <h3 className="text-sm font-semibold text-gray-400 mb-4">
              {selectedPost.replies.length} respuesta{selectedPost.replies.length !== 1 ? 's' : ''}
            </h3>

            <div className="space-y-4">
              {selectedPost.replies.map(reply => (
                <div key={reply.id} className="pl-4 border-l-2 border-border">
                  <div className="flex items-center gap-2 text-xs text-gray-500 mb-1">
                    <span className="font-medium text-gray-300">{reply.author}</span>
                    <span>·</span>
                    <span>{timeAgo(reply.timestamp)}</span>
                    <button className="ml-auto flex items-center gap-1 hover:text-white transition-colors">
                      <ThumbsUp size={11} /> {reply.likes}
                    </button>
                  </div>
                  <p className="text-sm text-gray-300">{reply.content}</p>
                </div>
              ))}
            </div>

            {/* Reply input */}
            <div className="mt-6 pt-4 border-t border-border">
              <textarea
                value={replyText}
                onChange={(e) => setReplyText(e.target.value)}
                placeholder="Escribe tu respuesta..."
                className="input min-h-[80px] resize-y text-sm"
              />
              <div className="flex justify-end mt-2">
                <button
                  onClick={handleReply}
                  disabled={!replyText.trim()}
                  className="btn-primary text-xs"
                >
                  Responder
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    )
  }

  // ─── Forum list view ───────────────────────────
  return (
    <div className="h-full flex flex-col p-3 gap-3">
      {/* Header */}
      <div className="flex items-center justify-between shrink-0">
        <div className="flex items-center gap-3">
          <h1 className="text-lg font-bold text-white">Comunidad</h1>
          <span className="text-sm text-gray-500">Foro de discusión de v2Free</span>
        </div>
        <button onClick={() => setShowNewPost(!showNewPost)} className="btn-primary flex items-center gap-1.5 text-xs">
          <Plus size={14} />
          Nuevo Hilo
        </button>
      </div>

      {/* New post form */}
      {showNewPost && (
        <div className="panel p-4 shrink-0 animate-slide-in">
          <h3 className="text-sm font-semibold text-white mb-3">Crear nuevo hilo</h3>
          <div className="space-y-3">
            <div className="flex gap-2">
              {CATEGORIES.map(cat => (
                <button
                  key={cat.id}
                  onClick={() => setNewPostCategory(cat.id)}
                  className={cn(
                    'px-3 py-1.5 rounded-md text-xs font-medium transition-colors border',
                    newPostCategory === cat.id
                      ? 'bg-accent/15 text-accent border-accent/30'
                      : 'text-gray-400 border-border hover:bg-white/5'
                  )}
                >
                  {cat.icon} {cat.label}
                </button>
              ))}
            </div>
            <input
              value={newPostTitle}
              onChange={(e) => setNewPostTitle(e.target.value)}
              placeholder="Título del hilo..."
              className="input text-sm"
            />
            <textarea
              value={newPostContent}
              onChange={(e) => setNewPostContent(e.target.value)}
              placeholder="Escribe tu mensaje..."
              className="input min-h-[100px] resize-y text-sm"
            />
            <div className="flex justify-end gap-2">
              <button onClick={() => setShowNewPost(false)} className="btn-ghost text-xs">Cancelar</button>
              <button
                disabled={!newPostTitle.trim() || !newPostContent.trim()}
                onClick={handleCreatePost}
                className="btn-primary text-xs"
              >
                Publicar
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Category cards */}
      <div className="grid grid-cols-3 gap-3 shrink-0">
        {CATEGORIES.map(cat => {
          const stats = categoryStats[cat.id]
          return (
            <button
              key={cat.id}
              onClick={() => setActiveCategory(activeCategory === cat.id ? 'all' : cat.id)}
              className={cn(
                'panel p-3 text-left transition-all border',
                activeCategory === cat.id
                  ? 'border-accent/30 bg-accent/5'
                  : 'border-transparent hover:bg-white/[0.02]'
              )}
            >
              <div className="flex items-center gap-2 mb-1">
                <span className="text-lg">{cat.icon}</span>
                <span className={cn('text-sm font-semibold', cat.color)}>{cat.label}</span>
              </div>
              <p className="text-[11px] text-gray-500 mb-2">{cat.description}</p>
              <div className="flex gap-3 text-[10px] text-gray-600">
                <span>{stats.posts} hilos</span>
                <span>{stats.replies} respuestas</span>
              </div>
            </button>
          )
        })}
      </div>

      {/* Filter tabs */}
      <div className="flex items-center gap-1 shrink-0">
        <button
          onClick={() => setActiveCategory('all')}
          className={cn(
            'px-3 py-1 rounded text-xs font-medium transition-colors',
            activeCategory === 'all' ? 'bg-accent/15 text-accent' : 'text-gray-500 hover:text-gray-300'
          )}
        >
          Todos ({posts.length})
        </button>
        {CATEGORIES.map(cat => (
          <button
            key={cat.id}
            onClick={() => setActiveCategory(cat.id)}
            className={cn(
              'px-3 py-1 rounded text-xs font-medium transition-colors',
              activeCategory === cat.id ? 'bg-accent/15 text-accent' : 'text-gray-500 hover:text-gray-300'
            )}
          >
            {cat.label} ({posts.filter(p => p.category === cat.id).length})
          </button>
        ))}
      </div>

      {/* Posts list */}
      <div className="flex-1 panel overflow-hidden flex flex-col">
        <div className="panel-header">
          <span className="flex items-center gap-2">
            <MessageSquare size={14} />
            {activeCategory === 'all' ? 'Todos los hilos' : CATEGORIES.find(c => c.id === activeCategory)?.label}
          </span>
          <span className="text-xs text-gray-500">{filteredPosts.length} hilos</span>
        </div>
        <div className="flex-1 overflow-auto">
          {filteredPosts.length === 0 ? (
            <div className="flex flex-col items-center justify-center h-full text-gray-500">
              <MessageSquare size={40} className="mb-3 text-gray-600" />
              <p className="text-sm font-medium">No hay hilos todavía</p>
              <p className="text-xs text-gray-600 mt-1">Sé el primero en abrir un hilo de discusión</p>
              <button
                onClick={() => setShowNewPost(true)}
                className="btn-primary flex items-center gap-1.5 text-xs mt-4"
              >
                <Plus size={14} />
                Crear primer hilo
              </button>
            </div>
          ) : (
          filteredPosts.map(post => {
            const cat = CATEGORIES.find(c => c.id === post.category)
            return (
              <button
                key={post.id}
                onClick={() => setSelectedPost(post)}
                className="w-full table-row flex items-center gap-3 px-4 py-3 text-left group"
              >
                {/* Pinned indicator */}
                <div className="w-5 shrink-0">
                  {post.pinned && <Pin size={12} className="text-accent" />}
                </div>

                {/* Post info */}
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 mb-0.5">
                    <span className={cn('text-[10px] px-1.5 py-0.5 rounded', cat?.color, 'bg-current/10')}>
                      <span className="text-inherit opacity-80">{cat?.icon} {cat?.label}</span>
                    </span>
                  </div>
                  <h3 className="text-sm font-medium text-gray-200 group-hover:text-white transition-colors truncate">
                    {post.title}
                  </h3>
                  <p className="text-xs text-gray-500 truncate mt-0.5">{post.content}</p>
                </div>

                {/* Meta */}
                <div className="flex items-center gap-4 shrink-0 text-xs text-gray-500">
                  <span className="flex items-center gap-1">
                    <User size={11} /> {post.author}
                  </span>
                  <span className="flex items-center gap-1">
                    <MessageSquare size={11} /> {post.replies.length}
                  </span>
                  <span className="flex items-center gap-1">
                    <ThumbsUp size={11} /> {post.likes}
                  </span>
                  <span className="w-16 text-right">{timeAgo(post.timestamp)}</span>
                  <ChevronRight size={14} className="text-gray-600 group-hover:text-gray-400" />
                </div>
              </button>
            )
          })
          )}
        </div>
      </div>
    </div>
  )
}
