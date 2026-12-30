import { useState, useEffect } from "react";
import { Link } from "react-router-dom";
import { Skeleton } from "../../components/ui/skeleton";
import { Card } from "../../components/ui/card";
import { Button } from "../../components/ui/button";
import { BellRing, MessageSquare, Reply, Plus, TrendingUp, Users, Search } from "lucide-react";
import { NewPostDialog } from "../../components/community/NewPostDialog";
import { PostCard } from "../../components/community/PostCard";
import { ReportModal, type ReportTarget } from "../../components/community/ReportModal";
import { SpaceCard } from "../../components/community/SpaceCard";
import { Input } from "../../components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../../components/ui/select";
import { PageHeader } from "../../components/ui/PageHeader";
import { useAuthContext } from "../../contexts/AuthContext";
import { useTheme } from "../../contexts/ThemeContext";
import {
  useCommunities,
  useCommunityFeed,
  useCommunityPosts,
} from "../../hooks/useCommunity";
import { useSpaces } from "../../hooks/useCommunitySpaces";

export default function Community() {
  const { user, isAuthenticated, openAuthModal } = useAuthContext();
  const { theme } = useTheme();
  const isDark = theme === "dark";

  const { data: communities = [], isLoading: isLoadingCommunities } =
    useCommunities();
  const { data: allSpaces = [] } = useSpaces();
  const spaces = allSpaces.filter((space) => !space.parent_slug && !space.is_joint);
  // One that no other community said yes to yet is only for the people in it
  const joint = allSpaces.filter((space) => space.is_joint && (space.partners.length > 1 || space.my_status === 'active'));
  // The others are on the page of their community
  const mine = allSpaces.filter((space) => space.parent_slug && ['active', 'requested'].includes(space.my_status ?? ''));
  const myOwn = [
    { id: 'committees', title: 'Your committees', spaces: mine.filter((space) => !space.is_group) },
    { id: 'groups', title: 'Your working groups', spaces: mine.filter((space) => space.is_group && !space.finished_at) },
  ];

  const [spaceSearch, setSpaceSearch] = useState("");
  const wanted = spaceSearch.trim().toLowerCase();
  // Also the committees and working groups, which are otherwise on the page of their community
  const foundSpaces = allSpaces.filter((space) => (!space.is_joint || joint.includes(space))
    && [space.name, space.short_name, space.description, space.parent_name].some((text) => text?.toLowerCase().includes(wanted)));

  const [selectedCategory, setSelectedCategory] = useState("all");
  const [sortBy, setSortBy] = useState("recent");
  const [onlyFollowed, setOnlyFollowed] = useState(false);
  const [currentPage, setCurrentPage] = useState(1);
  const itemsPerPage = 5;

  const [searchQuery, setSearchQuery] = useState("");
  const [debouncedSearchQuery, setDebouncedSearchQuery] = useState("");

  // Debounce search query changes by 500ms
  useEffect(() => {
    const handler = setTimeout(() => {
      setDebouncedSearchQuery(searchQuery);
      setCurrentPage(1);
    }, 500);
    return () => clearTimeout(handler);
  }, [searchQuery]);

  const isFeed = selectedCategory === "all";

  // Fetch feed with page, limit and sort parameters
  const feedQuery = useCommunityFeed({
    page: currentPage,
    limit: itemsPerPage,
    sort: sortBy,
    following: onlyFollowed || undefined,
  }, { enabled: isFeed });

  // Fetch specific community posts when not in global feed
  const postsQuery = useCommunityPosts(
    isFeed ? undefined : selectedCategory,
    {
      page: currentPage,
      limit: itemsPerPage,
      sort: sortBy,
    }
  );

  const queryToUse = isFeed ? feedQuery : postsQuery;
  const feedData = queryToUse.data;
  const isLoadingFeed = queryToUse.isLoading;
  const feedError = queryToUse.error;

  const feedPosts = feedData?.data ?? [];
  const totalPosts = feedData?.meta?.total ?? feedPosts.length;
  const totalPages = feedData?.meta?.pages ?? Math.ceil(totalPosts / itemsPerPage);

  const [isNewPostOpen, setIsNewPostOpen] = useState(false);

  // Reporting a post from the feed
  const [reportTarget, setReportTarget] = useState<ReportTarget | null>(null);
  const [reportedPosts, setReportedPosts] = useState<string[]>([]);

  const openReport = (postId: string) => {
    if (!isAuthenticated) {
      openAuthModal("Sign in to your Voche account to report inappropriate content.");
      return;
    }
    setReportTarget({ type: "post", id: postId });
  };

  const startPost = () => {
    if (!isAuthenticated) {
      openAuthModal("Sign in to your Voche account to start a discussion.");
      return;
    }
    setIsNewPostOpen(true);
  };

  const handlePageChange = (newPage: number) => {
    if (newPage > 0 && newPage <= totalPages) {
      setCurrentPage(newPage);
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  };

  // Client-side search filtering on the paginated/filtered dataset
  const filteredPosts = feedPosts.filter((post) => {
    const matchesSearch =
      post.title.toLowerCase().includes(debouncedSearchQuery.toLowerCase()) ||
      post.content.toLowerCase().includes(debouncedSearchQuery.toLowerCase());
    return matchesSearch;
  });

  // Build category tabs from communities + 'all'
  const categoryTabs = [
    {
      id: "all",
      name: "All Discussions",
      count: communities.reduce((acc, curr) => acc + curr.post_count, 0),
      dot: "bg-accent",
    },
    ...communities.map((c) => ({
      id: c.community_id,
      name: c.name,
      count: c.post_count,
      dot: "bg-accent",
    })),
  ];

  return (
    <div className="container mx-auto p-4 md:p-8 space-y-8 animate-in fade-in duration-500">
      <PageHeader
        title="Communities"
        description="Connect, share experiences, and support each other on the journey to better health."
        badgeText="Safe & Supportive Community"
        action={
          <Button
            variant="hero"
            className="gap-2 font-semibold transition-transform hover:scale-105 cursor-pointer"
            onClick={startPost}
          >
            <Plus size={20} />
            Start Discussion
          </Button>
        }
      />

      {spaces.length > 0 && (
        <section aria-labelledby="spaces-title" className="space-y-4">
          <div>
            <h2 id="spaces-title" className="text-xl font-semibold">Our communities</h2>
            <p className="text-sm text-muted-foreground">
              Each has its own members, discussions and admins. To find one person, look in
              the <Link to="/directory" className="font-medium text-primary-color hover:underline">people directory</Link>.
              Does your organisation want its own? <Link to="/communities/apply" className="font-medium text-primary-color hover:underline">Ask for a community</Link>.
            </p>
          </div>
          <div className="relative max-w-md">
            <Search className="absolute left-3 top-3 h-4 w-4 text-muted-foreground" aria-hidden="true" />
            <Input
              aria-label="Search communities" placeholder="Search communities, committees and groups" value={spaceSearch}
              onChange={(e) => setSpaceSearch(e.target.value)} className="pl-10"
            />
          </div>
          <p role="status" className={wanted ? "text-sm text-muted-foreground" : "sr-only"}>
            {wanted && (foundSpaces.length === 0 ? "No community matches your search." : `${foundSpaces.length} found`)}
          </p>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            {(wanted ? foundSpaces : spaces).map((space) => <SpaceCard key={space.slug} space={space} showParent={!!wanted} />)}
          </div>
        </section>
      )}

      {!wanted && joint.length > 0 && (
        <section aria-labelledby="joint-title" className="space-y-4">
          <div>
            <h2 id="joint-title" className="text-xl font-semibold">Joint spaces</h2>
            <p className="text-sm text-muted-foreground">Two or more communities run each of these together. You can join one without being a member of those communities.</p>
          </div>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            {joint.map((space) => <SpaceCard key={space.slug} space={space} />)}
          </div>
        </section>
      )}

      {!wanted && myOwn.map(({ id, title, spaces: own }) => own.length > 0 && (
        <section key={id} aria-labelledby={`${id}-title`} className="space-y-4">
          <h2 id={`${id}-title`} className="text-xl font-semibold">{title}</h2>
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {own.map((space) => <SpaceCard key={space.slug} space={space} showParent />)}
          </div>
        </section>
      ))}

      <div>
        <h2 className="text-xl font-semibold">Open forum</h2>
        <p className="text-sm text-muted-foreground">
          Everyone can read and join in. "All Discussions" also shows posts from the communities you can read.
        </p>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-7 gap-3">
        {isLoadingCommunities
          ? [...Array(7)].map((_, i) => (
              <Skeleton key={i} className="h-20 w-full rounded-xl" />
            ))
          : categoryTabs.map((category) => (
              <button
                key={category.id}
                type="button"
                aria-pressed={selectedCategory === category.id}
                className={`p-4 rounded-xl cursor-pointer transition-all duration-300 flex flex-col items-center text-center gap-2 border shadow-sm
                  ${
                    selectedCategory === category.id
                      ? "bg-primary-color text-primary-foreground shadow-lg scale-105 border-primary"
                      : !isDark
                        ? "bg-white text-zinc-900 hover:bg-zinc-50 hover:shadow-md hover:scale-105 border-zinc-200"
                        : "bg-zinc-900 text-zinc-100 hover:bg-zinc-800 hover:shadow-md hover:scale-105 border-zinc-800"
                  }`}
                onClick={() => {
                  setSelectedCategory(category.id);
                  setOnlyFollowed(false);
                  setCurrentPage(1);
                }}
              >
                <div className={`w-3 h-3 rounded-full ${category.dot}`} />
                <span className="font-semibold text-xs md:text-sm">
                  {category.name}
                </span>
                <span
                  className={`text-[10px] px-2 py-0.5 rounded-full ${
                    selectedCategory === category.id
                      ? "bg-primary-foreground text-primary"
                      : !isDark
                        ? "text-zinc-500 bg-zinc-100"
                        : "text-zinc-400 bg-zinc-800"
                  }`}
                >
                  {category.count}
                </span>
              </button>
            ))}
      </div>

      {/* Search and Filters */}
      <div className="flex flex-col md:flex-row gap-4 bg-muted/30 p-4 rounded-xl border border-muted">
        <div className="flex-1 relative">
          <Search className="absolute left-3 top-3 h-4 w-4 text-muted-foreground" />
          <Input
            aria-label="Search discussions"
            placeholder="Search discussions by topic, title, or keywords..."
            value={searchQuery}
            onChange={(e) => {
              setSearchQuery(e.target.value);
              setCurrentPage(1);
            }}
            className="pl-10 bg-background"
          />
        </div>
        <div className="flex flex-wrap gap-2">
          {isAuthenticated && (
            <Button
              type="button" variant={onlyFollowed ? "default" : "outline"} className="cursor-pointer" aria-pressed={onlyFollowed}
              onClick={() => {
                setOnlyFollowed(!onlyFollowed);
                setSelectedCategory("all");
                setCurrentPage(1);
              }}
            >
              <BellRing /> Discussions I follow
            </Button>
          )}
          <Select
            value={sortBy}
            onValueChange={(v) => {
              setSortBy(v);
              setCurrentPage(1);
            }}
          >
            <SelectTrigger aria-label="Sort discussions" className="w-[180px] bg-background">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="recent">Most Recent</SelectItem>
              <SelectItem value="popular">Most Popular</SelectItem>
              <SelectItem value="replies">Most Replies</SelectItem>
            </SelectContent>
          </Select>
        </div>
      </div>

      {/* Forum Stats */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          {
            icon: Users,
            label: "Active Members",
            value: communities
              .reduce((a, c) => a + c.member_count, 0)
              .toLocaleString(),
            color: "text-purple-color",
          },
          {
            icon: MessageSquare,
            label: "Discussions",
            value: feedPosts.length.toString(),
            color: "text-muted-foreground",
          },
          {
            icon: Reply,
            label: "Total Replies",
            value: feedPosts
              .reduce((a, p) => a + p.replies_count, 0)
              .toString(),
            color: "text-accent",
          },
          {
            icon: TrendingUp,
            label: "Communities",
            value: communities.length.toString(),
            color: "text-teal-color",
          },
        ].map((stat, i) => (
          <Card
            key={i}
            className="p-4 flex items-center justify-between hover:shadow-md transition-shadow"
          >
            <div>
              <div className="text-2xl font-bold">{stat.value}</div>
              <div className="text-sm text-muted-foreground">{stat.label}</div>
            </div>
            <div className={`hidden sm:block p-3 rounded-xl bg-muted/50 ${stat.color}`}>
              <stat.icon size={24} />
            </div>
          </Card>
        ))}
      </div>

      {isLoadingFeed ? (
        <div className="space-y-4">
          {[...Array(3)].map((_, i) => (
            <Card key={i} className="p-6 border-0">
              <div className="flex gap-4">
                <Skeleton className="w-12 h-12 rounded-full shrink-0" />
                <div className="flex-1 min-w-0 space-y-3">
                  <Skeleton className="h-5 w-3/4" />
                  <Skeleton className="h-4 w-full" />
                  <Skeleton className="h-4 w-2/3" />
                </div>
              </div>
            </Card>
          ))}
        </div>
      ) : feedError ? (
        <Card className="p-16 text-center border-0">
          <MessageSquare
            size={48}
            className="mx-auto mb-4 text-muted-foreground opacity-30"
          />
          <h2 className="text-lg font-medium mb-2">
            Failed to load discussions
          </h2>
          <p className="text-sm text-muted-foreground mb-6">
            Something went wrong. Please try again.
          </p>
          <Button onClick={() => window.location.reload()}>Retry</Button>
        </Card>
      ) : (
        <>
          <p role="status" className="sr-only">
            {filteredPosts.length === 1 ? "1 discussion on this page" : `${filteredPosts.length} discussions on this page`}
          </p>

          {/* Posts List */}
          <div className="space-y-4">
            {filteredPosts.map((post) => (
              <PostCard
                key={post.post_id}
                post={post}
                showSpace
                onReport={reportedPosts.includes(post.post_id) ? undefined : () => openReport(post.post_id)}
              />
            ))}
          </div>

          {/* Pagination */}
          {totalPages > 1 && (
            <div className="flex justify-center items-center gap-4 py-8">
              <Button
                variant="outline"
                onClick={() => handlePageChange(currentPage - 1)}
                disabled={currentPage === 1}
              >
                Previous
              </Button>
              <span className="text-sm font-medium">
                Page {currentPage} of {totalPages}
              </span>
              <Button
                variant="outline"
                onClick={() => handlePageChange(currentPage + 1)}
                disabled={currentPage === totalPages}
              >
                Next
              </Button>
            </div>
          )}

          {/* Empty State */}
          {filteredPosts.length === 0 && (
            <Card className="p-12 text-center border-dashed bg-muted/30">
              <MessageSquare
                size={48}
                className="mx-auto mb-4 text-muted-foreground opacity-30"
              />
              <h2 className="text-lg font-medium mb-2">No discussions found</h2>
              <p className="text-sm text-muted-foreground mb-6">
                {onlyFollowed && !debouncedSearchQuery
                  ? 'Open a discussion and choose "Follow" to find it here. You also follow the ones you write in.'
                  : "Try adjusting your search or be the first to start a new topic!"}
              </p>
              <Button
                className="gap-2 shadow-md cursor-pointer"
                onClick={startPost}
              >
                <Plus size={16} />
                Start New Discussion
              </Button>
            </Card>
          )}
        </>
      )}

      <NewPostDialog
        open={isNewPostOpen}
        onOpenChange={setIsNewPostOpen}
        communities={communities.map((c) => ({ id: c.community_id, name: c.name }))}
        communityId={isFeed ? communities[0]?.community_id ?? "" : selectedCategory}
        checkedFirst={user?.platform_role === "admin" ? undefined : "The VOCHE Team checks"}
        onPosted={() => setCurrentPage(1)}
      />

      <ReportModal
        target={reportTarget}
        onClose={() => setReportTarget(null)}
        onReported={(target) => setReportedPosts((prev) => [...prev, target.id])}
      />
    </div>
  );
}
