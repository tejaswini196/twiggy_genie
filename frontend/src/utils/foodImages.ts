const VEG_SAFE_IMAGE_POOL: Record<string, string[]> = {
  'South Indian': [
    '/images/south-indian.jpg',
    'https://images.unsplash.com/photo-1630383249896-424e482df921?auto=format&fit=crop&w=900&q=80',
    'https://images.unsplash.com/photo-1589301760014-d929f3979dbc?auto=format&fit=crop&w=900&q=80',
    'https://images.unsplash.com/photo-1668236543090-82eba5ee5976?auto=format&fit=crop&w=900&q=80',
    'https://images.unsplash.com/photo-1610192244261-3f33de3f55e4?auto=format&fit=crop&w=900&q=80',
  ],
  'North Indian': [
    'https://images.unsplash.com/photo-1546833999-b9f581a1996d?auto=format&fit=crop&w=900&q=80',
    'https://images.unsplash.com/photo-1631452180519-c014fe946bc7?auto=format&fit=crop&w=900&q=80',
    'https://images.unsplash.com/photo-1601050690597-df0568f70950?auto=format&fit=crop&w=900&q=80',
    '/images/street-food.jpg',
  ],
  Biryani: [
    'https://images.unsplash.com/photo-1596797038530-2c107229654b?auto=format&fit=crop&w=900&q=80',
    '/images/south-indian.jpg',
    '/images/street-food.jpg',
  ],
  Chinese: [
    '/images/chinese.jpg',
    'https://images.unsplash.com/photo-1585032226651-759b368d7246?auto=format&fit=crop&w=900&q=80',
    'https://images.unsplash.com/photo-1552611052-33e04de081de?auto=format&fit=crop&w=900&q=80',
    'https://images.unsplash.com/photo-1617093727343-374698b1b08d?auto=format&fit=crop&w=900&q=80',
  ],
  'Street Food': [
    '/images/street-food.jpg',
    'https://images.unsplash.com/photo-1601050690597-df0568f70950?auto=format&fit=crop&w=900&q=80',
    'https://images.unsplash.com/photo-1606491956689-2ea866880c84?auto=format&fit=crop&w=900&q=80',
    'https://images.unsplash.com/photo-1626132647523-66f5bf380027?auto=format&fit=crop&w=900&q=80',
  ],
  Healthy: [
    'https://images.unsplash.com/photo-1512621776951-a57141f2eefd?auto=format&fit=crop&w=900&q=80',
    'https://images.unsplash.com/photo-1546069901-ba9599a7e63c?auto=format&fit=crop&w=900&q=80',
    'https://images.unsplash.com/photo-1490645935967-10de6ba17061?auto=format&fit=crop&w=900&q=80',
    'https://images.unsplash.com/photo-1540420773420-3366772f4999?auto=format&fit=crop&w=900&q=80',
    'https://images.unsplash.com/photo-1505253716362-afaea1d3d1af?auto=format&fit=crop&w=900&q=80',
  ],
  Desserts: [
    'https://images.unsplash.com/photo-1551024601-bec78aea704b?auto=format&fit=crop&w=900&q=80',
    'https://images.unsplash.com/photo-1563805042-7684c019e1cb?auto=format&fit=crop&w=900&q=80',
    'https://images.unsplash.com/photo-1587314168485-3236d6710814?auto=format&fit=crop&w=900&q=80',
    'https://images.unsplash.com/photo-1578985545062-69928b1d9587?auto=format&fit=crop&w=900&q=80',
    'https://images.unsplash.com/photo-1488477181946-6428a0291777?auto=format&fit=crop&w=900&q=80',
  ],
};

// Visually verified non-veg photos (meat biryani, fish/prawns) — NEVER shown for veg/jain/egg items
const NONVEG_ONLY_IMAGES: Record<string, string[]> = {
  Biryani: [
    '/images/biryani.jpg',
    'https://images.unsplash.com/photo-1563379091339-03b21ab4a4f8?auto=format&fit=crop&w=900&q=80',
    'https://images.unsplash.com/photo-1589302168068-964664d93dc0?auto=format&fit=crop&w=900&q=80',
    'https://images.unsplash.com/photo-1633945274405-b6c8069047b0?auto=format&fit=crop&w=900&q=80',
    'https://images.unsplash.com/photo-1642821373181-696a54913963?auto=format&fit=crop&w=900&q=80',
  ],
  'North Indian': [
    'https://images.unsplash.com/photo-1565557623262-b51c2513a641?auto=format&fit=crop&w=900&q=80',
    'https://images.unsplash.com/photo-1585937421612-70a008356fbe?auto=format&fit=crop&w=900&q=80',
  ],
  Seafood: [
    '/images/seafood.jpg',
    'https://images.unsplash.com/photo-1559737558-2f5a35f4523b?auto=format&fit=crop&w=900&q=80',
    'https://images.unsplash.com/photo-1534422298391-e4f8c172dddb?auto=format&fit=crop&w=900&q=80',
    'https://images.unsplash.com/photo-1565680018434-b513d5e5fd47?auto=format&fit=crop&w=900&q=80',
    'https://images.unsplash.com/photo-1519708227418-c8fd9a32b7a2?auto=format&fit=crop&w=900&q=80',
  ],
};

// Neutral SVG placeholder when a cuisine/dish image is unavailable
export const NEUTRAL_FOOD_PLACEHOLDER =
  'data:image/svg+xml;utf8,' +
  encodeURIComponent(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 240"><rect width="400" height="240" fill="#fff7ed"/><circle cx="200" cy="110" r="46" fill="#fed7aa"/><text x="200" y="122" text-anchor="middle" font-family="sans-serif" font-size="34">🍽️</text><text x="200" y="185" text-anchor="middle" font-family="sans-serif" font-size="14" font-weight="600" fill="#9a3412">Twiggy Genie</text></svg>'
  );

// Only 100% visually verified vegetarian local images
export const LOCAL_VEG_SAFE_IMAGES = [
  '/images/south-indian.jpg',
  '/images/chinese.jpg',
  '/images/street-food.jpg',
] as const;

export const FALLBACK_FOOD_IMAGE = NEUTRAL_FOOD_PLACEHOLDER;

const LOCAL_VEG_CUISINE_FALLBACK: Record<string, string> = {
  'South Indian': '/images/south-indian.jpg',
  'North Indian': '/images/street-food.jpg',
  Biryani: '/images/south-indian.jpg',
  Chinese: '/images/chinese.jpg',
  'Street Food': '/images/street-food.jpg',
  Healthy: '/images/street-food.jpg',
  Desserts: '/images/south-indian.jpg',
};

function stableHash(input: string): number {
  let hash = 0;
  for (let i = 0; i < input.length; i += 1) {
    hash = (hash * 31 + input.charCodeAt(i)) >>> 0;
  }
  return hash;
}

function isVegRestricted(vegOrDiet?: string): boolean {
  return vegOrDiet === 'veg' || vegOrDiet === 'jain' || vegOrDiet === 'egg' || vegOrDiet === 'eggetarian';
}

export function getLocalFallbackImage(
  cuisine: string,
  seed?: string,
  vegType?: string
): string {
  const strictVeg = isVegRestricted(vegType);
  if (!strictVeg && cuisine === 'Seafood') {
    return '/images/seafood.jpg';
  }
  if (!strictVeg && cuisine === 'Biryani') {
    return '/images/biryani.jpg';
  }
  if (LOCAL_VEG_CUISINE_FALLBACK[cuisine] && !seed) {
    return LOCAL_VEG_CUISINE_FALLBACK[cuisine];
  }
  if (seed) {
    return LOCAL_VEG_SAFE_IMAGES[stableHash(seed) % LOCAL_VEG_SAFE_IMAGES.length];
  }
  return LOCAL_VEG_CUISINE_FALLBACK[cuisine] || NEUTRAL_FOOD_PLACEHOLDER;
}

export function getCuisineImage(cuisine: string, seed?: string, vegType?: string): string {
  const strictVeg = isVegRestricted(vegType);
  const pool =
    !strictVeg && NONVEG_ONLY_IMAGES[cuisine]
      ? NONVEG_ONLY_IMAGES[cuisine]
      : VEG_SAFE_IMAGE_POOL[cuisine];
  if (!pool || pool.length === 0) return NEUTRAL_FOOD_PLACEHOLDER;
  if (!seed) return pool[0];
  return pool[stableHash(seed) % pool.length];
}

const ALL_VEG_SAFE_IMAGES: string[] = Array.from(
  new Set(Object.values(VEG_SAFE_IMAGE_POOL).flat())
);

export function getUniqueRestaurantImage(
  cuisine: string,
  seed: string,
  used: Set<string>,
  diet?: string
): string {
  const strictVeg = isVegRestricted(diet);
  const cuisinePool =
    (!strictVeg && NONVEG_ONLY_IMAGES[cuisine]) || VEG_SAFE_IMAGE_POOL[cuisine] || [];
  const start = cuisinePool.length > 0 ? stableHash(seed) % cuisinePool.length : 0;
  for (let i = 0; i < cuisinePool.length; i += 1) {
    const candidate = cuisinePool[(start + i) % cuisinePool.length];
    if (!used.has(candidate)) {
      used.add(candidate);
      return candidate;
    }
  }
  const fallbackStart = stableHash(seed) % ALL_VEG_SAFE_IMAGES.length;
  for (let i = 0; i < ALL_VEG_SAFE_IMAGES.length; i += 1) {
    const candidate = ALL_VEG_SAFE_IMAGES[(fallbackStart + i) % ALL_VEG_SAFE_IMAGES.length];
    if (!used.has(candidate)) {
      used.add(candidate);
      return candidate;
    }
  }
  return getCuisineImage(cuisine, seed, diet);
}

export function getDishImage(dishName: string, cuisine: string, vegType?: string): string {
  const name = dishName.toLowerCase();
  const strictVeg = isVegRestricted(vegType);

  if (/dosa|idli|vada|upma|uttapam|sambar|rasam|pongal|appam|payasam/.test(name)) {
    return getCuisineImage('South Indian', dishName, vegType);
  }
  if (/biryani|pulao|haleem|dum/.test(name)) {
    return getCuisineImage('Biryani', dishName, vegType);
  }
  if (/noodle|fried rice|manchurian|chilli|momos|hakka|schezwan|spring roll|soup/.test(name)) {
    return getCuisineImage('Chinese', dishName, vegType);
  }
  if (!strictVeg && /prawn|fish|crab|seafood|calamari|salmon|pomfret|surmai|chettinad/.test(name)) {
    return getCuisineImage('Seafood', dishName, vegType);
  }
  if (/chaat|pani puri|samosa|pav bhaji|vada pav|bhel|tikki|kachori|dabeli|roll/.test(name)) {
    return getCuisineImage('Street Food', dishName, vegType);
  }
  if (/salad|bowl|quinoa|khichdi|sprout|smoothie|oats|grilled|avocado/.test(name)) {
    return getCuisineImage('Healthy', dishName, vegType);
  }
  if (/gulab|rasmalai|brownie|cake|ice cream|kheer|halwa|kulfi|dessert|jalebi|laddu|mousse/.test(name)) {
    return getCuisineImage('Desserts', dishName, vegType);
  }
  if (/paneer|dal|naan|roti|paratha|butter chicken|tikka|curry|masala|chole|rajma/.test(name)) {
    return getCuisineImage('North Indian', dishName, vegType);
  }
  if (strictVeg && cuisine === 'Seafood') {
    return NEUTRAL_FOOD_PLACEHOLDER;
  }
  return getCuisineImage(cuisine, dishName, vegType);
}
