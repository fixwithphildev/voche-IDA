import { useState, useEffect } from "react";
import { useSearchParams } from "react-router-dom";
import { useSavedTrials } from "../../hooks/useSavedTrials";
import { Skeleton } from "../../components/ui/skeleton";

import { PageHeader } from "../../components/ui/PageHeader";
import { Card } from "../../components/ui/card";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Label } from "../../components/ui/label";
import { Switch } from "../../components/ui/switch";
import { TrialAlertModal } from "../../components/trials/TrialAlertModal";
import { useAuthContext } from "../../contexts/AuthContext";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../../components/ui/select";

import { useTrials } from "../../hooks/useTrials";
import { useTopics } from "../../hooks/useTopics";
import { BlockCard } from "../../components/blocks/BlockCard";
import { useSaveTrial } from "../../hooks/useSaveTrial";

import {
  Search,
  Filter,
  MapPin,
  Building,
  FileText,
  Heart,
  FlaskConical,
  BellPlus,
  X,
} from "lucide-react";

const DISEASE_OPTIONS = [
  "all", "HIV", "Cancer", "Diabetes",
  "Cardiovascular", "Alzheimer's", "Lung Cancer", "Breast Cancer",
];

const PHASE_OPTIONS = [
  "all", "Phase 1", "Phase 2", "Phase 3", "Phase 4", "Post-Market",
];

const STATUS_OPTIONS = [
  "all", "Not yet recruiting", "Recruiting", "Active", "Completed", "Suspended", "Terminated"
];

export default function Trials() {
  // ?topic= (a topic slug), as linked from a topic page
  const [params, setParams] = useSearchParams();
  const topic = params.get("topic") ?? "";
  const { data: topics } = useTopics();
  const topicName = topics?.find((t) => t.slug === topic)?.name ?? topic;
  const clearTopic = () => {
    setParams({}, { replace: true });
    setCurrentPage(1);
  };
  const { toggleSave, isSaved } = useSaveTrial();
  const { isAuthenticated, openAuthModal } = useAuthContext();
  const [eligibleForMe, setEligibleForMe] = useState(false);
  const { savedTrialIds: savedTrials } = useSavedTrials();

  const [searchQuery, setSearchQuery] = useState("");
  const [selectedDisease, setSelectedDisease] = useState("all");
  const [selectedPhase, setSelectedPhase] = useState("all");
  const [selectedStatus, setSelectedStatus] = useState("all");
  const [locationQuery, setLocationQuery] = useState("");
  const [sponsorQuery, setSponsorQuery] = useState("");
  const [showMoreFilters, setShowMoreFilters] = useState(false);
  const [currentPage, setCurrentPage] = useState(1);
  const itemsPerPage = 6;

  const [debouncedSearchQuery, setDebouncedSearchQuery] = useState("");
  const [debouncedLocationQuery, setDebouncedLocationQuery] = useState("");
  const [debouncedSponsorQuery, setDebouncedSponsorQuery] = useState("");

  useEffect(() => {
    const handler = setTimeout(() => {
      setDebouncedSearchQuery(searchQuery);
    }, 500);
    return () => clearTimeout(handler);
  }, [searchQuery]);

  useEffect(() => {
    const handler = setTimeout(() => {
      setDebouncedLocationQuery(locationQuery);
    }, 500);
    return () => clearTimeout(handler);
  }, [locationQuery]);

  useEffect(() => {
    const handler = setTimeout(() => {
      setDebouncedSponsorQuery(sponsorQuery);
    }, 500);
    return () => clearTimeout(handler);
  }, [sponsorQuery]);

  const {
    data: trials = [],
    isLoading,
    error,
  } = useTrials({
    search: debouncedSearchQuery,
    disease: selectedDisease,
    phase: selectedPhase,
    status: selectedStatus,
    location: debouncedLocationQuery,
    sponsor: debouncedSponsorQuery,
    eligibleForMe: isAuthenticated && eligibleForMe,
    topic: topic || undefined,
    // shortcut: one request of up to 100 trials, paged in the browser; switch to server paging when lists grow past that
    limit: 100,
  });
  const countryCount = new Set(trials.flatMap((t) => t.countries ?? [])).size;

  const totalPages = Math.ceil(trials.length / itemsPerPage);
  const paginatedTrials = trials.slice(
    (currentPage - 1) * itemsPerPage,
    currentPage * itemsPerPage,
  );

  const handlePageChange = (page: number) => {
    if (page > 0 && page <= totalPages) {
      setCurrentPage(page);
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  };

  return (
    <div className="container mx-auto p-6 space-y-8 animate-in fade-in slide-in-from-bottom-3 duration-500">
      <PageHeader
        title="Clinical Trial Navigator"
        description="Discover clinical trials that match your profile."
        badgeText={`${trials.length} Active Trials`}
        variant="green"
        action={
          <div className="hidden md:block">
            <div className="w-20 h-20 bg-white/20 rounded-full flex items-center justify-center backdrop-blur-md shadow-lg">
              <FlaskConical size={32} className="text-white" />
            </div>
          </div>
        }
      />

      {/* Search + Filters */}
      <Card className="p-6 border-0 shadow-sm bg-background/60 backdrop-blur-sm">
        <div className="space-y-5">
          <div className="relative">
            <Search className="absolute left-4 top-3.5 h-4 w-4 text-muted-foreground" />
            <Input
              placeholder="Search trials by disease, title, or location..."
              value={searchQuery}
              onChange={(e) => {
                setSearchQuery(e.target.value);
                setCurrentPage(1);
              }}
              className="pl-10 h-12 bg-muted border-0"
            />
          </div>

          <div className="grid md:grid-cols-3 gap-4">
            <Select
              value={selectedDisease}
              onValueChange={(v) => {
                setSelectedDisease(v);
                setCurrentPage(1);
              }}
            >
              <SelectTrigger className="h-11 bg-muted border-0">
                <SelectValue placeholder="Disease Area" />
              </SelectTrigger>
              <SelectContent>
                {DISEASE_OPTIONS.map((disease) => (
                  <SelectItem key={disease} value={disease}>
                    {disease === "all" ? "All Diseases" : disease}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>

            <Select
              value={selectedPhase}
              onValueChange={(v) => {
                setSelectedPhase(v);
                setCurrentPage(1);
              }}
            >
              <SelectTrigger className="h-11 bg-muted border-0">
                <SelectValue placeholder="Trial Phase" />
              </SelectTrigger>
              <SelectContent>
                {PHASE_OPTIONS.map((phase) => (
                  <SelectItem key={phase} value={phase}>
                    {phase === "all" ? "All Phases" : phase}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>

            <Button 
              variant="outline" 
              className={`h-11 flex gap-2 border-0 cursor-pointer transition-all ${showMoreFilters ? 'bg-primary/10 text-primary font-bold' : ''}`}
              onClick={() => setShowMoreFilters(!showMoreFilters)}
            >
              <Filter size={16} />
              {showMoreFilters ? "Less Filters" : "More Filters"}
            </Button>
          </div>

          {showMoreFilters && (
            <div className="grid md:grid-cols-3 gap-4 pt-2 animate-in fade-in duration-300 slide-in-from-top-2">
              <Select
                value={selectedStatus}
                onValueChange={(v) => {
                  setSelectedStatus(v);
                  setCurrentPage(1);
                }}
              >
                <SelectTrigger className="h-11 bg-muted border-0">
                  <SelectValue placeholder="Trial Status" />
                </SelectTrigger>
                <SelectContent>
                  {STATUS_OPTIONS.map((status) => (
                    <SelectItem key={status} value={status}>
                      {status === "all" ? "All Statuses" : status}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>

              <div className="relative">
                <MapPin className="absolute left-3 top-3.5 h-4 w-4 text-muted-foreground" />
                <Input
                  placeholder="Location (e.g. USA, France)"
                  value={locationQuery}
                  onChange={(e) => {
                    setLocationQuery(e.target.value);
                    setCurrentPage(1);
                  }}
                  className="pl-9 h-11 bg-muted border-0"
                />
              </div>

              <div className="relative">
                <Building className="absolute left-3 top-3.5 h-4 w-4 text-muted-foreground" />
                <Input
                  placeholder="Sponsor (e.g. BioMed, WHO)"
                  value={sponsorQuery}
                  onChange={(e) => {
                    setSponsorQuery(e.target.value);
                    setCurrentPage(1);
                  }}
                  className="pl-9 h-11 bg-muted border-0"
                />
              </div>
            </div>
          )}

          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pt-1">
            {isAuthenticated ? (
              <div className="flex items-center gap-3">
                <Switch
                  id="eligible-for-me"
                  checked={eligibleForMe}
                  onCheckedChange={(checked) => {
                    setEligibleForMe(checked);
                    setCurrentPage(1);
                  }}
                />
                <Label htmlFor="eligible-for-me" className="text-sm cursor-pointer">
                  Only trials matching my profile
                </Label>
              </div>
            ) : (
              <div />
            )}
            {isAuthenticated ? (
              <TrialAlertModal>
                <Button variant="outline" className="h-11 gap-2 cursor-pointer">
                  <BellPlus size={16} />
                  Create Trial Alert
                </Button>
              </TrialAlertModal>
            ) : (
              <Button
                variant="outline"
                className="h-11 gap-2 cursor-pointer"
                onClick={() => openAuthModal("Sign in to your Voche account to create trial alerts.")}
              >
                <BellPlus size={16} />
                Create Trial Alert
              </Button>
            )}
          </div>
        </div>
      </Card>

      {topic && (
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <span>Showing trials for the topic <strong>{topicName}</strong></span>
          <Button variant="outline" size="sm" className="border-[hsl(var(--border))]" onClick={clearTopic}>
            <X aria-hidden="true" /> Show all trials
          </Button>
        </div>
      )}

      {/* Stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {[
          { label: "Total Trials", value: trials.length, color: "text-[hsl(var(--primary))]" },
          { label: "Disease Areas", value: DISEASE_OPTIONS.length - 1, color: "text-[hsl(var(--teal))]" },
          { label: "Countries", value: countryCount, color: "text-[hsl(var(--lime))]" },
          { label: "Saved Trials", value: savedTrials.length, color: "text-[hsl(var(--blue))]" },
        ].map((stat, i) => (
          <Card key={i} className="p-5 text-center rounded-xl border-0">
            <div className={`text-3xl font-bold ${stat.color} mb-1`}>{stat.value}</div>
            <div className="text-xs uppercase text-muted-foreground tracking-wide mt-1">{stat.label}</div>
          </Card>
        ))}
      </div>

      {/* Loading state */}
      {isLoading ? (
        <div className="space-y-4">
          {[...Array(3)].map((_, i) => (
            <Card key={i} className="p-6 border-0">
              <div className="space-y-4">
                <div className="flex gap-2">
                  <Skeleton className="h-5 w-20 rounded-full" />
                  <Skeleton className="h-5 w-16 rounded-full" />
                  <Skeleton className="h-5 w-24 rounded-full" />
                </div>
                <Skeleton className="h-6 w-3/4" />
                <Skeleton className="h-4 w-full" />
                <Skeleton className="h-4 w-2/3" />
                <div className="grid md:grid-cols-2 gap-4 pt-2">
                  <div className="space-y-3">
                    <Skeleton className="h-10 rounded-lg" />
                    <Skeleton className="h-10 rounded-lg" />
                  </div>
                  <div className="space-y-3">
                    <Skeleton className="h-10 rounded-lg" />
                    <Skeleton className="h-10 rounded-lg" />
                  </div>
                </div>
              </div>
            </Card>
          ))}
        </div>
      ) : error ? (
        <Card className="p-16 text-center border-0">
          <div className="w-16 h-16 bg-red-100 rounded-full flex items-center justify-center mx-auto mb-4">
            <FileText size={30} className="text-red-400" />
          </div>
          <h3 className="text-xl font-semibold mb-2">Failed to load trials</h3>
          <p className="text-muted-foreground text-sm">
            {/* e.g. "Add your condition or country to your profile to use this filter" */}
            {eligibleForMe && (error as { message?: string }).message
              ? (error as { message?: string }).message
              : "Something went wrong. Please try again."}
          </p>
          {eligibleForMe ? (
            <Button variant="outline" className="mt-6 border-0 cursor-pointer" onClick={() => setEligibleForMe(false)}>
              Show all trials
            </Button>
          ) : (
            <Button variant="outline" className="mt-6 border-0 cursor-pointer" onClick={() => window.location.reload()}>
              Retry
            </Button>
          )}
        </Card>
      ) : (
        <div className="grid md:grid-cols-2 gap-6">
          {paginatedTrials.map((trial) => (
            <BlockCard
              key={trial.trial_id}
              kind="trial"
              title={trial.title}
              summary={trial.summary || "No summary yet."}
              href={`/trials/${trial.trial_id}`}
              trustLabel={trial.trust_label}
              tags={[trial.status, trial.countries?.join(", ") || "Location not specified"]}
              corner={
                <Button
                  variant="ghost"
                  size="icon"
                  onClick={() => toggleSave(trial.trial_id)}
                  aria-pressed={isSaved(trial.trial_id)}
                  aria-label={`${isSaved(trial.trial_id) ? "Remove from saved" : "Save"}: ${trial.title}`}
                  className="rounded-full"
                >
                  <Heart
                    size={20}
                    aria-hidden="true"
                    className={isSaved(trial.trial_id) ? "fill-red-500 text-red-500" : "text-muted-foreground"}
                  />
                </Button>
              }
            />
          ))}
        </div>
      )}

      {/* Pagination */}
      {!isLoading && !error && trials.length > itemsPerPage && (
        <div className="flex justify-center items-center gap-4 py-8">
          <Button
            variant="outline"
            className="border-0 cursor-pointer"
            disabled={currentPage === 1}
            onClick={() => handlePageChange(currentPage - 1)}
          >
            Previous
          </Button>
          <span className="text-sm font-medium">
            Page {currentPage} of {totalPages}
          </span>
          <Button
            variant="outline"
            className="border-0 cursor-pointer"
            disabled={currentPage === totalPages}
            onClick={() => handlePageChange(currentPage + 1)}
          >
            Next
          </Button>
        </div>
      )}

      {/* Empty state */}
      {!isLoading && !error && trials.length === 0 && (
        <Card className="p-16 text-center border-0">
          <div className="w-16 h-16 bg-muted rounded-full flex items-center justify-center mx-auto mb-4">
            <FileText size={30} className="opacity-50" />
          </div>
          <h3 className="text-xl font-semibold mb-2">No trials found</h3>
          <p className="text-muted-foreground text-sm">Try adjusting your search or filters.</p>
          <Button
            variant="outline"
            className="mt-6 border-0 cursor-pointer"
            onClick={() => {
              setSearchQuery("");
              setSelectedDisease("all");
              setSelectedPhase("all");
              setSelectedStatus("all");
              setLocationQuery("");
              setSponsorQuery("");
              clearTopic();
            }}
          >
            Clear Filters
          </Button>
        </Card>
      )}
    </div>
  );
}