export type AwsServiceKey =
  | "ec2"
  | "s3"
  | "iam"
  | "cloudwatch"
  | "elb"
  | "billing"
  | "vpc"
  | "rds"
  | "lambda"
  | "cloudtrail"
  | "services";

interface IconProps {
  size?: number;
  className?: string;
}

export function MiniCloudBrandLogo({ size = 28 }: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 36 36"
      fill="none"
      aria-hidden="true"
      style={{ flexShrink: 0 }}
    >
      <rect width="36" height="36" rx="6" fill="#232F3E" />
      <path
        d="M18 6L28 11.5V22.5L18 28L8 22.5V11.5L18 6Z"
        stroke="#FF9900"
        strokeWidth="2"
        fill="rgba(255,153,0,0.14)"
      />
      <path d="M18 6V17M18 17L28 11.5M18 17L8 11.5M18 17V28" stroke="#FF9900" strokeWidth="1.6" />
      <path
        d="M10 30.5C13.5 32.8 22.5 32.8 26 30.5"
        stroke="#FF9900"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function AwsServiceIcon({
  service,
  size = 36,
}: {
  service: AwsServiceKey;
  size?: number;
}) {
  switch (service) {
    case "ec2":
      return (
        <svg width={size} height={size} viewBox="0 0 40 40" fill="none" aria-hidden="true">
          <rect width="40" height="40" rx="6" fill="#ED7100" />
          <rect x="12" y="12" width="16" height="16" rx="2" stroke="#fff" strokeWidth="2" />
          <rect x="16" y="16" width="8" height="8" rx="1" fill="#fff" />
          <path
            d="M15 8V12M20 8V12M25 8V12M15 28V32M20 28V32M25 28V32M8 15H12M8 20H12M8 25H12M28 15H32M28 20H32M28 25H32"
            stroke="#fff"
            strokeWidth="1.8"
            strokeLinecap="round"
          />
        </svg>
      );
    case "s3":
      return (
        <svg width={size} height={size} viewBox="0 0 40 40" fill="none" aria-hidden="true">
          <rect width="40" height="40" rx="6" fill="#3F8624" />
          <path
            d="M11 13L13.5 29C13.7 30.3 16.5 31.3 20 31.3C23.5 31.3 26.3 30.3 26.5 29L29 13"
            stroke="#fff"
            strokeWidth="2"
            strokeLinejoin="round"
          />
          <ellipse cx="20" cy="13" rx="9" ry="3.2" stroke="#fff" strokeWidth="2" fill="rgba(255,255,255,0.18)" />
          <path d="M12.2 21C14.5 22.3 25.5 22.3 27.8 21" stroke="#fff" strokeWidth="1.6" />
        </svg>
      );
    case "iam":
      return (
        <svg width={size} height={size} viewBox="0 0 40 40" fill="none" aria-hidden="true">
          <rect width="40" height="40" rx="6" fill="#DD344C" />
          <path
            d="M20 8L30 12.5V20.5C30 26.2 25.8 30.6 20 32.5C14.2 30.6 10 26.2 10 20.5V12.5L20 8Z"
            stroke="#fff"
            strokeWidth="2"
            fill="rgba(255,255,255,0.12)"
          />
          <circle cx="20" cy="17.5" r="3.2" stroke="#fff" strokeWidth="2" />
          <path d="M14.5 26C15.6 23.4 24.4 23.4 25.5 26" stroke="#fff" strokeWidth="2" strokeLinecap="round" />
        </svg>
      );
    case "cloudwatch":
      return (
        <svg width={size} height={size} viewBox="0 0 40 40" fill="none" aria-hidden="true">
          <rect width="40" height="40" rx="6" fill="#E7157B" />
          <circle cx="18.5" cy="18.5" r="8" stroke="#fff" strokeWidth="2" />
          <path d="M24.5 24.5L31 31" stroke="#fff" strokeWidth="2.4" strokeLinecap="round" />
          <path
            d="M13 18.5H15.5L17.2 15L19.5 22L21.3 18.5H24"
            stroke="#fff"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      );
    case "elb":
      return (
        <svg width={size} height={size} viewBox="0 0 40 40" fill="none" aria-hidden="true">
          <rect width="40" height="40" rx="6" fill="#8C4FFF" />
          <circle cx="12" cy="20" r="3" fill="#fff" />
          <circle cx="28" cy="11.5" r="2.8" stroke="#fff" strokeWidth="2" />
          <circle cx="28" cy="20" r="2.8" stroke="#fff" strokeWidth="2" />
          <circle cx="28" cy="28.5" r="2.8" stroke="#fff" strokeWidth="2" />
          <path
            d="M15 20H25M14.5 18.5L25.3 12.2M14.5 21.5L25.3 27.8"
            stroke="#fff"
            strokeWidth="1.8"
          />
        </svg>
      );
    case "billing":
      return (
        <svg width={size} height={size} viewBox="0 0 40 40" fill="none" aria-hidden="true">
          <rect width="40" height="40" rx="6" fill="#2E73B8" />
          <rect x="10" y="10" width="20" height="20" rx="2.5" stroke="#fff" strokeWidth="2" />
          <path d="M14 25V20M18 25V16M22 25V18M26 25V14" stroke="#fff" strokeWidth="2.2" strokeLinecap="round" />
        </svg>
      );
    case "vpc":
      return (
        <svg width={size} height={size} viewBox="0 0 40 40" fill="none" aria-hidden="true">
          <rect width="40" height="40" rx="6" fill="#8C4FFF" />
          <path
            d="M12.5 26H28C30.5 26 32 24.3 32 22.1C32 20 30.6 18.4 28.5 18.1C27.8 14.3 24.5 11.5 20.5 11.5C16.7 11.5 13.6 14.1 12.8 17.6C10.1 18 8 20.2 8 22.8C8 24.8 9.8 26 12.5 26Z"
            stroke="#fff"
            strokeWidth="2"
            fill="rgba(255,255,255,0.14)"
          />
          <rect x="15" y="19" width="10" height="8" rx="1.5" stroke="#fff" strokeWidth="1.8" fill="#8C4FFF" />
        </svg>
      );
    case "rds":
      return (
        <svg width={size} height={size} viewBox="0 0 40 40" fill="none" aria-hidden="true">
          <rect width="40" height="40" rx="6" fill="#3B48CC" />
          <ellipse cx="20" cy="12" rx="9" ry="3.2" stroke="#fff" strokeWidth="2" fill="rgba(255,255,255,0.18)" />
          <path d="M11 12V27C11 28.8 15 30.2 20 30.2C25 30.2 29 28.8 29 27V12" stroke="#fff" strokeWidth="2" />
          <path d="M11 17C11 18.8 15 20.2 20 20.2C25 20.2 29 18.8 29 17" stroke="#fff" strokeWidth="1.8" />
          <path d="M11 22C11 23.8 15 25.2 20 25.2C25 25.2 29 23.8 29 22" stroke="#fff" strokeWidth="1.8" />
        </svg>
      );
    case "lambda":
      return (
        <svg width={size} height={size} viewBox="0 0 40 40" fill="none" aria-hidden="true">
          <rect width="40" height="40" rx="6" fill="#ED7100" />
          <path
            d="M14 11H18.5L26 29H22L19 21.5L14 29H10.5L17 19L14 11Z"
            fill="#fff"
          />
        </svg>
      );
    case "cloudtrail":
      return (
        <svg width={size} height={size} viewBox="0 0 40 40" fill="none" aria-hidden="true">
          <rect width="40" height="40" rx="6" fill="#E7157B" />
          <path
            d="M10 26H29M11 21L16 15L21 19L29 12"
            stroke="#fff"
            strokeWidth="2.2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <circle cx="29" cy="12" r="2.2" fill="#fff" />
        </svg>
      );
    case "services":
      return (
        <svg width={size} height={size} viewBox="0 0 40 40" fill="none" aria-hidden="true">
          <rect width="40" height="40" rx="6" fill="#232F3E" />
          <rect x="10" y="10" width="8" height="8" rx="1.5" fill="#FF9900" />
          <rect x="22" y="10" width="8" height="8" rx="1.5" stroke="#fff" strokeWidth="1.8" />
          <rect x="10" y="22" width="8" height="8" rx="1.5" stroke="#fff" strokeWidth="1.8" />
          <rect x="22" y="22" width="8" height="8" rx="1.5" fill="#0073BB" />
        </svg>
      );
  }
}

const CATEGORY_COLORS: Record<string, string> = {
  Compute: "#ED7100",
  Containers: "#ED7100",
  Storage: "#3F8624",
  Database: "#3B48CC",
  "Networking & Content Delivery": "#8C4FFF",
  "Security, Identity & Compliance": "#DD344C",
  "Management & Governance": "#E7157B",
  "Machine Learning & AI": "#01A88D",
  Analytics: "#8C4FFF",
  "Developer Tools": "#2E73B8",
  "Application Integration": "#E7157B",
  "AWS Cost Management": "#2E73B8",
  "Migration & Transfer": "#3F8624",
  "Front-End Web & Mobile": "#DD344C",
  "Internet of Things": "#3F8624",
  "Media Services": "#ED7100",
  "Business Applications": "#2E73B8",
  "End User Computing": "#01A88D",
  Blockchain: "#8C4FFF",
  "Quantum Technologies": "#3B48CC",
  "Robotics & Satellite": "#ED7100",
  "Gaming & Spatial Tech": "#8C4FFF",
};

export function AwsCategoryIcon({
  category,
  size = 28,
}: {
  category: string;
  size?: number;
}) {
  const color = CATEGORY_COLORS[category] ?? "#232F3E";
  const initials = category
    .split(/[\s,&]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() ?? "")
    .join("");
  return (
    <svg width={size} height={size} viewBox="0 0 36 36" fill="none" aria-hidden="true" style={{ flexShrink: 0 }}>
      <rect width="36" height="36" rx="6" fill={color} />
      <text
        x="18"
        y="22.5"
        textAnchor="middle"
        fill="#FFFFFF"
        fontSize="12"
        fontWeight="700"
        fontFamily="Amazon Ember, Inter, sans-serif"
      >
        {initials || "AW"}
      </text>
    </svg>
  );
}
