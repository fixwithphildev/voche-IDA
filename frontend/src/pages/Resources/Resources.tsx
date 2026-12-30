import { PageHeader } from "../../components/ui/PageHeader";
import { useState, useEffect } from "react";
import { Skeleton } from "../../components/ui/skeleton";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Card } from "../../components/ui/card";
import { Button } from "../../components/ui/button";
import { Badge } from "../../components/ui/badge";
import {
  BookOpen,
  Video,
  FileText,
  Download,
  Star,
  Clock,
  Globe,
  Search,
  Filter,
  Play,
  Award,
  TrendingUp,
  Plus,
  CheckCircle2,
  XCircle,
} from "lucide-react";
import { useAuthContext } from "../../contexts/AuthContext";
import { useTheme } from "../../contexts/ThemeContext";
import { SharedFrom } from "../../components/community/SharedFrom";
import { SubmitResourceModal } from "../../components/resources/SubmitResourceModal";
import { Input } from "../../components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../../components/ui/select";
import { resourceService } from "../../services/resourceService";
import type { Resource } from "../../types/db";
import { DISEASE_AREAS, RESOURCE_CATEGORIES } from "../../utils/resourceCategories";
import { languageName, languages } from "../../utils/languages";
import { isSecurity } from "../../utils/userTypes";
import { TakenOutResources } from "../../components/resources/TakenOutResources";
import { CardLink } from "../../components/ui/CardLink";

const resourceTypes = [
  {
    id: "all",
    name: "All Resources",
    icon: BookOpen,
    color: "bg-primary-color",
  },
  { id: "video", name: "Videos", icon: Video, color: "bg-accent" },
  { id: "document", name: "Documents", icon: FileText, color: "bg-primary-color" },
  { id: "toolkit", name: "Toolkits", icon: Download, color: "bg-teal-color" },
  { id: "course", name: "Courses", icon: Award, color: "bg-purple-color" },
];

const BACK = { path: "/resources", name: "Resources" }; // also from one that a community shared with everyone

const categories = ["All", ...RESOURCE_CATEGORIES];

export default function ResourceLibrary() {
  const navigate = useNavigate();

  const [searchQuery, setSearchQuery] = useState("");
  const [selectedType, setSelectedType] = useState("all");
  const [selectedCategory, setSelectedCategory] = useState("All");
  const [sortBy, setSortBy] = useState("most_popular");
  const [currentPage, setCurrentPage] = useState(1);
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [selectedLanguage, setSelectedLanguage] = useState("All");
  const [selectedDisease, setSelectedDisease] = useState("All");
  const [selectedFeatured, setSelectedFeatured] = useState<boolean | null>(null);

  const [debouncedSearch, setDebouncedSearch] = useState("");
  // Debounce search 500ms
  useEffect(() => {
    const t = setTimeout(() => setDebouncedSearch(searchQuery), 500);
    return () => clearTimeout(t);
  }, [searchQuery]);

  // Task 1: useQuery(['resources'], getAll)
    const { data, isLoading, isError } = useQuery({
    queryKey: [
      "resources",
      debouncedSearch,
      selectedType,
      selectedCategory,
      sortBy,
      currentPage,
      selectedLanguage,
      selectedDisease,
      selectedFeatured,
    ],
    queryFn: () =>
      resourceService.getAll({
        search: debouncedSearch,
        type: selectedType,
        category: selectedCategory,
        sort: sortBy,
        page: currentPage,
        limit: 9,
        language: selectedLanguage,
        diseaseArea: selectedDisease,
        featured: selectedFeatured !== null ? selectedFeatured : undefined,
      }),
    staleTime: 5 * 60 * 1000,
  });

  const resources = data?.data || [];
  const totalPages = data?.meta?.pages || 1;

  // Sharing resources: verified HCPs, approved organization members and admins
  const { isAuthenticated, user } = useAuthContext();
  const { theme } = useTheme();
  const isDark = theme === "dark";
  const [isSubmitOpen, setIsSubmitOpen] = useState(false);
  const { data: access } = useQuery({
    queryKey: ["resources", "can-submit", isAuthenticated],
    queryFn: resourceService.canSubmit,
    enabled: isAuthenticated,
    staleTime: 5 * 60 * 1000,
  });
  const canSubmit = !!access?.can_submit;
  const { data: mine } = useQuery({
    queryKey: ["resources", "mine"],
    queryFn: resourceService.getMine,
    enabled: canSubmit,
  });
  // Published ones are in the list below; show what is still waiting or was turned down.
  // What was sent to a community is on the page of that community
  const openSubmissions = (mine?.data ?? []).filter((r) => r.approval_status !== "approved" && !r.community_slug);

  const getTypeIcon = (type: string) => {
    const typeConfig = resourceTypes.find((t) => t.id === type);
    return typeConfig ? typeConfig.icon : FileText;
  };

  const renderStars = (rating: number) => {
    return Array.from({ length: 5 }, (_, i) => (
      <Star
        key={i}
        size={12}
        className={
          i < Math.floor(rating)
            ? "fill-yellow-400 text-yellow-400"
            : "text-gray-300"
        }
      />
    ));
  };



  if (isError) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <Card className="p-12 text-center max-w-md">
          <BookOpen
            className="mx-auto mb-4 text-muted-foreground/30"
            size={48}
          />
          <h3 className="text-xl font-bold mb-2">Failed to load resources</h3>
          <p className="text-muted-foreground mb-6">
            Could not connect to the server. Please try again.
          </p>
          <Button onClick={() => window.location.reload()}>Retry</Button>
        </Card>
      </div>
    );
  }

  return (
    <div className="container mx-auto p-4 md:p-8 space-y-8 animate-in fade-in duration-500">
      <PageHeader
        title="Educational Hub & Resources"
        description="Access comprehensive educational materials, toolkits, and training resources."
        action={
          <div className="flex flex-col items-stretch gap-3">
            <div className="flex gap-4 text-sm font-medium bg-white/10 backdrop-blur-md p-4 rounded-xl shadow-inner text-white">
              <div className="flex flex-col items-center gap-1">
                <BookOpen size={20} />
                <span>{data?.meta?.total || 0}+ Items</span>
              </div>
              <div className="w-px bg-white/20 h-full"></div>
              <div className="flex flex-col items-center gap-1">
                <Globe size={20} />
                <span>25 Langs</span>
              </div>
              <div className="w-px bg-white/20 h-full"></div>
              <div className="flex flex-col items-center gap-1">
                <Award size={20} />
                <span>Certified</span>
              </div>
            </div>
            {canSubmit && (
              <Button
                onClick={() => setIsSubmitOpen(true)}
                variant="hero"
                className="gap-2 font-semibold cursor-pointer"
              >
                <Plus size={16} />
                Share a resource
              </Button>
            )}
          </div>
        }
      />

      {canSubmit && (
        <SubmitResourceModal
          open={isSubmitOpen}
          onOpenChange={setIsSubmitOpen}
        />
      )}

      {openSubmissions.length > 0 && (
        <Card className="p-5 space-y-3">
          <div>
            <h2 className="font-semibold">Your submissions</h2>
            <p className="text-sm text-muted-foreground">
              Resources you shared that aren't in the hub.
            </p>
          </div>
          <ul className="divide-y divide-border">
            {openSubmissions.map((submission) => (
              <li key={submission.resource_id} className="flex flex-col gap-1 py-3 sm:flex-row sm:items-center sm:justify-between">
                <button
                  type="button"
                  onClick={() => navigate(`/resources/${submission.resource_id}`)}
                  className="text-left font-medium hover:text-primary-color cursor-pointer"
                >
                  {submission.title}
                </button>
                {submission.approval_status === "rejected" ? (
                  <div className="flex flex-col items-start gap-1 sm:items-end">
                    <Badge variant="outline" className={`gap-1 ${isDark ? "border-red-500/40 bg-red-500/15 text-red-300" : "border-red-300 bg-red-100 text-red-800"}`}>
                      <XCircle size={12} aria-hidden="true" /> Not approved
                    </Badge>
                    {submission.rejection_reason && (
                      <p className="text-xs text-muted-foreground max-w-md sm:text-right">
                        {submission.rejection_reason}
                      </p>
                    )}
                  </div>
                ) : submission.approval_status === "archived" ? (
                  <div className="flex flex-col items-start gap-1 sm:items-end">
                    <Badge variant="outline">{submission.withdrawn ? "You took it out" : "Taken out"}</Badge>
                    {submission.rejection_reason && (
                      <p className="text-xs text-muted-foreground max-w-md sm:text-right">{submission.rejection_reason}</p>
                    )}
                  </div>
                ) : (
                  <Badge variant="outline" className={`gap-1 self-start sm:self-auto ${isDark ? "border-amber-500/40 bg-amber-500/15 text-amber-300" : "border-amber-300 bg-amber-100 text-amber-800"}`}>
                    <Clock size={12} aria-hidden="true" /> Waiting for review
                  </Badge>
                )}
              </li>
            ))}
          </ul>
          {openSubmissions.some((submission) => submission.approval_status === "pending") && (
            <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
              <CheckCircle2 size={12} aria-hidden="true" />
              You'll get a notification when an admin decides.
            </p>
          )}
        </Card>
      )}

      <TakenOutResources canSee={isSecurity(user)} />

      {/* Resource Types */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
        {resourceTypes.map((type) => {
          const Icon = type.icon;
          const isActive = selectedType === type.id;
          return (
            <button
              key={type.id}
              type="button"
              aria-pressed={isActive}
              className={`p-4 text-left rounded-xl cursor-pointer transition-all duration-300 border group/tab
                ${
                  isActive
                    ? "bg-primary-color text-primary-foreground shadow-md border-primary-color/20"
                    : "bg-card text-card-foreground shadow-sm hover:bg-primary-muted hover:text-primary hover:border-primary/30"
                }`}
              onClick={() => {
                setSelectedType(type.id);
                setCurrentPage(1);
              }}
            >
              <div
                className={`w-10 h-10 rounded-lg flex items-center justify-center mb-3 shadow-sm transition-all duration-300
                  ${
                    isActive
                      ? "bg-white text-brand-blue"
                      : "bg-primary-color/10 text-primary-color"
                  }`}
              >
                <Icon size={20} />
              </div>
              <span className="font-semibold text-sm">{type.name}</span>
            </button>
          );
        })}
      </div>

      {/* Search and Filters */}
      <Card className="p-6 border-border/60 shadow-sm">
        <div className="space-y-4">
          <div className="relative">
            <Search className="absolute left-3 top-3 h-4 w-4 text-muted-foreground" />
            <Input
              aria-label="Search resources"
              placeholder="Search resources by title, topic, or description..."
              value={searchQuery}
              onChange={(e) => {
                setSearchQuery(e.target.value);
                setCurrentPage(1);
              }}
              className="pl-10 h-11"
            />
          </div>

          <div className="flex flex-col md:flex-row gap-4">
            <div className="flex-1">
              <label htmlFor="filter-category" className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-1.5 block">
                Category
              </label>
              <Select
                value={selectedCategory}
                onValueChange={(v) => {
                  setSelectedCategory(v);
                  setCurrentPage(1);
                }}
              >
                <SelectTrigger id="filter-category" className="h-10 cursor-pointer">
                  <SelectValue placeholder="All Categories" />
                </SelectTrigger>
                <SelectContent>
                  {categories.map((category) => (
                    <SelectItem key={category} value={category} className="cursor-pointer">
                      {category}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <div className="flex-1">
              <label htmlFor="filter-disease" className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-1.5 block">
                Disease area
              </label>
              <Select
                value={selectedDisease}
                onValueChange={(v) => {
                  setSelectedDisease(v);
                  setCurrentPage(1);
                }}
              >
                <SelectTrigger id="filter-disease" className="h-10 cursor-pointer">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {["All", ...DISEASE_AREAS].map((area) => (
                    <SelectItem key={area} value={area} className="cursor-pointer">
                      {area}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <div className="flex-1">
              <label htmlFor="filter-sort" className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-1.5 block">
                Sort By
              </label>
              <Select value={sortBy} onValueChange={setSortBy}>
                <SelectTrigger id="filter-sort" className="h-10 cursor-pointer">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="most_popular" className="cursor-pointer">Most Popular</SelectItem>
                  <SelectItem value="highest_rated" className="cursor-pointer">Highest Rated</SelectItem>
                  <SelectItem value="newest" className="cursor-pointer">Most Recent</SelectItem>
                </SelectContent>
              </Select>
            </div>

            <div className="flex items-end">
              <Button
                variant={showAdvanced ? "default" : "outline"}
                onClick={() => setShowAdvanced(!showAdvanced)}
                aria-expanded={showAdvanced}
                className="gap-2 h-10 border-dashed cursor-pointer"
              >
                <Filter size={16} />
                Advanced Filters
              </Button>
            </div>
          </div>

          {/* Collapsible Advanced Filters */}
          {showAdvanced && (
            <div className="pt-4 border-t border-dashed grid grid-cols-1 md:grid-cols-2 gap-4 animate-in slide-in-from-top-2 duration-200">
              <div>
                <label htmlFor="filter-language" className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-1.5 block">
                  Language
                </label>
                <Select
                  value={selectedLanguage}
                  onValueChange={(v) => {
                    setSelectedLanguage(v);
                    setCurrentPage(1);
                  }}
                >
                  <SelectTrigger id="filter-language" className="h-10 cursor-pointer">
                    <SelectValue placeholder="Select Language" />
                  </SelectTrigger>
                  <SelectContent>
                    {[{ code: "All", name: "All" }, ...languages].map((lang) => (
                      <SelectItem key={lang.code} value={lang.code} className="cursor-pointer">
                        {lang.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>

              <div>
                <label htmlFor="filter-featured" className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-1.5 block">
                  Featured Status
                </label>
                <Select
                  value={selectedFeatured === null ? "all" : String(selectedFeatured)}
                  onValueChange={(v) => {
                    setSelectedFeatured(v === "all" ? null : v === "true");
                    setCurrentPage(1);
                  }}
                >
                  <SelectTrigger id="filter-featured" className="h-10 cursor-pointer">
                    <SelectValue placeholder="Featured Status" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all" className="cursor-pointer">All Items</SelectItem>
                    <SelectItem value="true" className="cursor-pointer">Featured Only</SelectItem>
                    <SelectItem value="false" className="cursor-pointer">Non-Featured Only</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>
          )}
        </div>
      </Card>

      {/* Featured Resources */}
      {resources.filter((r: Resource) => r.featured).length > 0 && (
        <div className="space-y-4">
          <div className="flex items-center gap-2 mb-4">
            <div className="bg-accent/10 p-2 rounded-lg">
              <TrendingUp className="text-accent" size={20} />
            </div>
            <h2 className="text-xl font-bold">Featured & Trending</h2>
          </div>
          <div className="grid md:grid-cols-3 gap-6">
            {resources
              .filter((r: Resource) => r.featured)
              .slice(0, 3)
              .map((resource: Resource) => {
                const TypeIcon = getTypeIcon(resource.type);
                return (
                  <Card
                    key={resource.resource_id}
                    className="p-6 hover:shadow-lg transition-shadow group"
                  >
                    <div className="flex items-start justify-between mb-4">
                      <div className="bg-muted p-2.5 rounded-xl">
                        <TypeIcon size={24} className="text-muted-foreground" />
                      </div>
                      <Badge
                        className="trust-coral"
                      >
                        Featured
                      </Badge>
                    </div>
                    <h3 className="font-bold text-lg mb-2 group-hover:text-primary transition-colors line-clamp-2">
                      {resource.title}
                    </h3>
                    <p className="text-sm text-muted-foreground mb-4 line-clamp-2">
                      {resource.description}
                    </p>
                    <div className="flex items-center justify-between text-xs font-medium text-muted-foreground mb-5 bg-background/50 p-2 rounded-lg">
                      <span className="capitalize">{resource.type}</span>
                      <div className="flex items-center gap-1">
                        {renderStars(resource.rating)}
                        <span className="ml-1 text-foreground">
                          ({resource.rating})
                        </span>
                      </div>
                    </div>
                    <Button
                      size="sm"
                      className="w-full shadow-md group-hover:scale-[1.02] transition-transform cursor-pointer"
                      onClick={() =>
                        navigate(`/resources/${resource.resource_id}`, { state: { back: BACK } })
                      }
                    >
                      Access Resource
                    </Button>
                  </Card>
                );
              })}
          </div>
        </div>
      )}

      {/* All Resources Grid */}
      <div className="space-y-4 pt-4">
        <h2 className="text-xl font-bold text-foreground">All Resources</h2>
        <p role="status" className="sr-only">{isLoading ? "" : `${resources.length} ${resources.length === 1 ? 'resource' : 'resources'} on this page`}</p>
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6">
          {isLoading && resources.length === 0 ? (
            [...Array(6)].map((_, i) => (
              <Card key={i} className="p-5 rounded-xl border-0 bg-card space-y-4">
                <div className="flex justify-between items-start">
                  <Skeleton className="w-10 h-10 rounded-xl" />
                  <Skeleton className="w-20 h-5" />
                </div>
                <Skeleton className="h-6 w-3/4" />
                <Skeleton className="h-4 w-full" />
                <Skeleton className="h-4 w-5/6" />
                <div className="space-y-3 mb-5 pt-3 border-t border-dashed">
                  <div className="flex justify-between">
                    <Skeleton className="h-3 w-16" />
                    <Skeleton className="h-3 w-16" />
                  </div>
                  <Skeleton className="h-4 w-24" />
                </div>
                <div className="flex gap-2.5 mt-auto">
                  <Skeleton className="h-9 flex-1" />
                  <Skeleton className="h-9 w-16" />
                </div>
              </Card>
            ))
          ) : (
            resources.map((resource: Resource) => {
            const TypeIcon = getTypeIcon(resource.type);
            return (
              <Card
                key={resource.resource_id}
                className="p-5 hover:shadow-xl transition-all duration-300 cursor-pointer border-transparent hover:border-border/80 group flex flex-col h-full bg-card"
                onClick={() => navigate(`/resources/${resource.resource_id}`, { state: { back: BACK } })}
              >
                <div className="flex items-start justify-between mb-4">
                  <div className="bg-muted p-2.5 rounded-xl group-hover:bg-primary/10 transition-colors">
                    <TypeIcon
                      size={20}
                      className="text-muted-foreground group-hover:text-primary"
                    />
                  </div>
                  <Badge variant="outline" className="text-xs bg-muted/30">
                    {resource.category}
                  </Badge>
                </div>

                <h3 className="font-bold text-lg mb-2 group-hover:text-primary transition-colors line-clamp-2">
                  <CardLink to={`/resources/${resource.resource_id}`} back={BACK}>{resource.title}</CardLink>
                </h3>
                <SharedFrom item={resource} className="mb-2" />
                <p className="text-sm text-muted-foreground mb-4 line-clamp-3 flex-grow">
                  {resource.description}
                </p>

                <div className="space-y-3 mb-5 pt-3 border-t border-dashed">
                  <div className="flex items-center justify-between text-xs text-muted-foreground">
                    <span className="flex items-center gap-1.5">
                      <Globe size={12} />
                      {languageName(resource.language)}
                    </span>
                    {resource.disease_area && <span>{resource.disease_area}</span>}
                    {resource.duration && (
                      <span className="flex items-center gap-1.5">
                        <Clock size={12} />
                        {resource.duration}
                      </span>
                    )}
                  </div>
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-1">
                      {renderStars(resource.rating)}
                      <span className="text-xs text-muted-foreground ml-1">
                        ({resource.rating})
                      </span>
                    </div>
                    {resource.downloads > 0 && (
                      <div className="flex items-center gap-1 text-xs text-muted-foreground font-medium bg-muted px-2 py-0.5 rounded-full">
                        <Download size={10} />
                        {resource.downloads.toLocaleString()}
                      </div>
                    )}
                  </div>
                </div>

                <div className="flex gap-2.5 mt-auto">
                  {resource.type === "video" ? (
                    <Button
                      size="sm"
                      className="flex-1 gap-2 shadow-sm cursor-pointer"
                      onClick={(e) => {
                        e.stopPropagation();
                        navigate(`/resources/${resource.resource_id}`, { state: { back: BACK } });
                      }}
                    >
                      <Play size={14} />
                      Watch
                    </Button>
                  ) : resource.type === "course" ? (
                    <Button
                      size="sm"
                      className="flex-1 gap-2 shadow-sm cursor-pointer"
                      onClick={(e) => {
                        e.stopPropagation();
                        navigate(`/resources/${resource.resource_id}`, { state: { back: BACK } });
                      }}
                    >
                      <Award size={14} />
                      Start
                    </Button>
                  ) : (
                    <Button
                      size="sm"
                      className="flex-1 gap-2 shadow-sm cursor-pointer"
                      onClick={(e) => {
                        e.stopPropagation();
                        navigate(`/resources/${resource.resource_id}`, { state: { back: BACK } });
                      }}
                    >
                      <Download size={14} />
                      Get
                    </Button>
                  )}
                  <Button
                    size="sm"
                    variant="outline"
                    className="px-3 cursor-pointer"
                    onClick={(e) => {
                      e.stopPropagation();
                      navigate(`/resources/${resource.resource_id}`, { state: { back: BACK } });
                    }}
                  >
                    Details
                  </Button>
                </div>
              </Card>
            );
          })
        )}
        </div>
      </div>

      {/* Empty State */}
      {resources.length === 0 && (
        <Card className="p-16 text-center">
          <BookOpen
            size={64}
            className="mx-auto mb-4 text-muted-foreground opacity-20"
          />
          <h3 className="text-lg font-bold mb-2">No resources found</h3>
          <p className="text-sm text-muted-foreground">
            Try adjusting your search criteria or filters.
          </p>
        </Card>
      )}

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="flex justify-center items-center gap-4 py-8">
          <Button
            variant="outline"
            disabled={currentPage === 1}
            onClick={() => setCurrentPage((p) => p - 1)}
          >
            Previous
          </Button>
          <span className="text-sm font-medium">
            Page {currentPage} of {totalPages}
          </span>
          <Button
            variant="outline"
            disabled={currentPage === totalPages}
            onClick={() => setCurrentPage((p) => p + 1)}
          >
            Next
          </Button>
        </div>
      )}

      {/* Learning Paths */}
      <Card className="p-8 bg-card border border-border/60 shadow-sm">
        <div className="flex items-center gap-4 mb-6">
          <div className="trust-teal p-3 rounded-xl">
            <Award size={24} />
          </div>
          <div>
            <h3 className="font-bold text-lg text-foreground">
              Structured Learning Paths
            </h3>
            <p className="text-sm text-muted-foreground">
              Follow curated sequences of resources for comprehensive learning
            </p>
          </div>
        </div>
        <div className="grid md:grid-cols-3 gap-6">
          {[
            {
              title: "Clinical Trial Participation",
              modules: 4,
              duration: "6 hours",
            },
            {
              title: "Healthcare Advocacy 101",
              modules: 6,
              duration: "8 hours",
            },
            {
              title: "Understanding Infectious Diseases",
              modules: 5,
              duration: "10 hours",
            },
          ].map((path, i) => (
            <Button
              key={i}
              variant="outline"
              className="h-auto p-5 text-left group whitespace-normal transition-all"
            >
              <div>
                <div className="font-bold mb-1 group-hover:text-primary transition-colors text-foreground">
                  {path.title}
                </div>
                <div className="text-xs text-muted-foreground font-medium flex items-center gap-2">
                  <span className="trust-teal px-2 py-0.5 rounded text-[10px] uppercase tracking-wide">
                    Path
                  </span>
                  {path.modules} modules • {path.duration}
                </div>
              </div>
            </Button>
          ))}
        </div>
      </Card>
    </div>
  );
}