import { Card, CardContent } from "./ui/card";
import { LucideIcon } from "lucide-react";

interface StatsCardProps {
  title: string;
  value: number;
  icon: LucideIcon;
  color: "red" | "orange" | "green" | "blue";
}

const colorClasses = {
  red: "bg-red-50 text-red-600 border-red-100",
  orange: "bg-orange-50 text-orange-600 border-orange-100",
  green: "bg-green-50 text-green-600 border-green-100",
  blue: "bg-blue-50 text-blue-600 border-blue-100"
};

const bgClasses = {
  red: "bg-red-100",
  orange: "bg-orange-100",
  green: "bg-green-100",
  blue: "bg-blue-100"
};

export function StatsCard({ title, value, icon: Icon, color }: StatsCardProps) {
  return (
    <Card className={`border ${colorClasses[color]}`}>
      <CardContent className="flex items-center gap-4 p-6">
        <div className={`flex size-12 items-center justify-center rounded-lg ${bgClasses[color]}`}>
          <Icon className="size-6" />
        </div>
        <div>
          <p className="text-sm font-medium text-muted-foreground">{title}</p>
          <p className="mt-1 text-2xl font-bold">{value}</p>
        </div>
      </CardContent>
    </Card>
  );
}
