import { useQueryClient } from '@tanstack/react-query';
import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import { Card } from '../components/ui/card';
import { Button } from '../components/ui/button';
import { Badge } from '../components/ui/badge';
import {
  AtSign, Bell, Check, Trash2, MessageSquare,
  FlaskConical, Calendar, Info, Clock, ShieldAlert, BadgeCheck, BookOpen, Building2, Users,
} from 'lucide-react';
import { PageHeader } from '../components/ui/PageHeader';
import { toast } from 'sonner';
import type { NotificationType } from '../types/db';
import { apiClient } from '../lib/apiClient';
import { USERS } from '../lib/api';
import { useNotificationFeed } from '../hooks/useNotifications';

export default function Notifications() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { isAuthenticated, isLoading: authLoading } = useAuth();
  const [filter, setFilter] = useState<'all' | 'unread'>('all');

  useEffect(() => {
    if (!authLoading && !isAuthenticated) {
      navigate('/login');
    }
  }, [authLoading, isAuthenticated, navigate]);

  const { data: notifData, isLoading: loadingNotifs } = useNotificationFeed();

  const notifications = notifData?.data ?? [];
  const unreadCount = notifData?.unread_count ?? 0;

  const filteredNotifications = notifications.filter((n: any) => {
    if (filter === 'unread') return !n.read;
    return true;
  });

  const handleMarkAsRead = async (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await apiClient.patch(`${USERS.NOTIFICATIONS}/${id}/read`);
      queryClient.invalidateQueries({ queryKey: ['notifications'] });
    } catch {
      toast.error('Could not mark as read');
    }
  };

  const handleMarkAllRead = async () => {
    try {
      await apiClient.patch(`${USERS.NOTIFICATIONS}/mark-all-read`);
      queryClient.invalidateQueries({ queryKey: ['notifications'] });
      toast.success('All notifications marked as read');
    } catch {
      toast.error('Could not mark all as read');
    }
  };

  const handleDelete = async (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await apiClient.delete(`${USERS.NOTIFICATIONS}/${id}`);
      queryClient.invalidateQueries({ queryKey: ['notifications'] });
      toast.success('Notification removed');
    } catch {
      toast.error('Could not delete notification');
    }
  };

  const handleClearAll = async () => {
    try {
      await apiClient.patch(`${USERS.NOTIFICATIONS}/mark-all-read`);
      queryClient.invalidateQueries({ queryKey: ['notifications'] });
      toast.success('All notifications cleared');
    } catch {
      toast.error('Could not clear notifications');
    }
  };

  const getIcon = (type: NotificationType) => {
    switch (type) {
      case 'trial_match':
      case 'trial_alert': return FlaskConical;
      case 'community_reply':
      case 'community_like': return MessageSquare;
      case 'community_mention': return AtSign;
      case 'community_update': return Users;
      case 'event_reminder':
      case 'event_update': return Calendar;
      case 'system_announcement': return Info;
      case 'moderation_action': return ShieldAlert;
      case 'verification_update': return BadgeCheck;
      case 'resource_update': return BookOpen;
      case 'org_request_update': return Building2;
      default: return Bell;
    }
  };

  const getColor = (type: NotificationType) => {
    switch (type) {
      case 'trial_match':
      case 'trial_alert': return 'bg-primary-color/10 text-primary-color';
      case 'community_reply':
      case 'community_mention':
      case 'community_update':
      case 'community_like': return 'bg-secondary text-secondary-foreground';
      case 'event_reminder':
      case 'event_update': return 'trust-coral';
      case 'moderation_action': return 'trust-amber';
      case 'verification_update': return 'trust-teal';
      case 'resource_update': return 'bg-primary-color/10 text-primary-color';
      default: return 'bg-muted-color text-muted-foreground';
    }
  };

  const openNotification = async (notification: any) => {
    if (!notification.read) {
      await apiClient.patch(`${USERS.NOTIFICATIONS}/${notification.notification_id}/read`);
      queryClient.invalidateQueries({ queryKey: ['notifications'] });
    }
    if (notification.link) navigate(notification.link);
  };

  return (
    <div className="container mx-auto p-4 md:p-8 max-w-4xl space-y-6 animate-in fade-in duration-500">
      <PageHeader
        title="Notifications"
        description="Stay updated with your latest alerts, messages, and reminders."
        badgeText={`${unreadCount} Unread`}
        action={
          <div className="hidden md:block">
            <div className="w-16 h-16 bg-white/20 rounded-full flex items-center justify-center backdrop-blur-md shadow-lg">
              <Bell size={32} className="text-white" />
            </div>
          </div>
        }
      />

      <div className="flex flex-col sm:flex-row justify-between items-center gap-4 bg-muted/30 p-4 rounded-xl border border-muted/50">
        <div className="flex flex-wrap justify-center gap-2">
          <Button
            variant={filter === 'all' ? 'default' : 'outline'}
            aria-pressed={filter === 'all'}
            onClick={() => setFilter('all')}
            size="sm"
            className="rounded-full shadow-sm"
          >
            All Notifications
          </Button>
          <Button
            variant={filter === 'unread' ? 'default' : 'outline'}
            aria-pressed={filter === 'unread'}
            onClick={() => setFilter('unread')}
            size="sm"
            className="rounded-full shadow-sm"
          >
            Unread
            {unreadCount > 0 && (
              <Badge className="ml-2 bg-white text-brand-blue">
                {unreadCount}
              </Badge>
            )}
          </Button>
        </div>

        <div className="flex flex-wrap justify-center gap-2">
          {notifications.some((n: any) => !n.read) && (
            <Button
              variant="ghost"
              size="sm"
              onClick={handleMarkAllRead}
              className="text-primary-color hover:bg-primary-color/5 hover:text-primary-color"
            >
              <Check size={16} className="mr-2" /> Mark all read
            </Button>
          )}
          {notifications.length > 0 && (
            <Button
              variant="ghost"
              size="sm"
              onClick={handleClearAll}
              className="text-destructive-color hover:bg-destructive/5 hover:text-destructive-color"
            >
              <Trash2 size={16} className="mr-2" /> Clear all
            </Button>
          )}
        </div>
      </div>

      {/* Notifications List */}
      <div className="space-y-3">
        {loadingNotifs ? (
          <div className="space-y-3">
            {[...Array(3)].map((_, i) => (
              <Card key={i} className="p-4">
                <div className="animate-pulse flex gap-4">
                  <div className="w-10 h-10 bg-muted rounded-full shrink-0" />
                  <div className="flex-1 space-y-2">
                    <div className="h-4 w-3/4 bg-muted rounded" />
                    <div className="h-3 w-full bg-muted rounded" />
                  </div>
                </div>
              </Card>
            ))}
          </div>
        ) : filteredNotifications.length === 0 ? (
          <Card className="p-16 text-center border-dashed bg-muted/20">
            <Bell className="mx-auto mb-4 text-muted-foreground/30" size={48} />
            <h2 className="text-lg font-bold mb-2">No notifications found</h2>
            <p className="text-muted-foreground">
              {filter === 'unread' ? "You're all caught up!" : "You have no notifications yet."}
            </p>
            {filter === 'unread' && notifications.length > 0 && (
              <Button variant="link" onClick={() => setFilter('all')} className="mt-2">
                View all history
              </Button>
            )}
          </Card>
        ) : (
          filteredNotifications.map((notification: any) => {
            const Icon = getIcon(notification.type);
            const colorClass = getColor(notification.type);

            return (
              <Card
                key={notification.notification_id}
                className={`p-4 transition-all duration-200 cursor-pointer border hover:border-primary/40 hover:shadow-md group relative overflow-hidden ${
                  !notification.read
                    ? 'bg-primary-color/5 border-primary-color/20 dark:bg-primary-color/10'
                    : 'bg-card border-border/60 hover:bg-muted/30'
                }`}
                onClick={() => openNotification(notification)}
              >
                {!notification.read && (
                  <div className="absolute left-0 top-0 bottom-0 w-1 bg-primary" />
                )}

                <div className="flex gap-4 items-start">
                  <div className={`w-10 h-10 rounded-full flex items-center justify-center shrink-0 ${colorClass}`}>
                    <Icon size={20} />
                  </div>

                  <div className="flex-1 min-w-0">
                    <div className="flex justify-between items-start gap-2 mb-1">
                      <h2 className={`font-semibold text-sm ${!notification.read ? 'text-foreground' : 'text-muted-foreground'}`}>
                        {/* The whole card can be clicked with a mouse. This is the button for the keyboard */}
                        <button type="button" className="text-left cursor-pointer rounded-sm" onClick={e => { e.stopPropagation(); openNotification(notification); }}>
                          {!notification.read && <span className="sr-only">Unread: </span>}
                          {notification.title}
                        </button>
                      </h2>
                      <div className="flex items-center gap-2 shrink-0">
                        <span className="text-xs text-muted-foreground flex items-center gap-1">
                          <Clock size={10} />
                          {new Date(notification.created_at).toLocaleDateString()}
                        </span>
                        {!notification.read && (
                          <Button
                            size="icon"
                            variant="ghost"
                            className="h-6 w-6 rounded-full text-muted-foreground hover:bg-primary-color/10 hover:text-primary-color"
                            title="Mark as read"
                            onClick={(e) => handleMarkAsRead(notification.notification_id, e)}
                          >
                            <div className="w-2 h-2 bg-primary rounded-full" />
                          </Button>
                        )}
                      </div>
                    </div>
                    <p className={`text-sm ${!notification.read ? 'text-foreground/90' : 'text-muted-foreground'} pr-12 break-words`}>
                      {notification.message}
                    </p>
                  </div>

                  <div className="flex flex-col gap-1 opacity-0 group-hover:opacity-100 group-focus-within:opacity-100 [@media(hover:none)]:opacity-100 transition-opacity absolute right-4 top-1/2 -translate-y-1/2 bg-popover shadow-md border border-border rounded-lg p-1 z-10">
                    <Button
                      size="icon"
                      variant="ghost"
                      className="h-8 w-8 text-destructive hover:bg-destructive/10 hover:text-destructive rounded-md"
                      onClick={(e) => handleDelete(notification.notification_id, e)}
                      title="Delete"
                    >
                      <Trash2 size={16} />
                    </Button>
                  </div>
                </div>
              </Card>
            );
          })
        )}
      </div>
    </div>
  );
}