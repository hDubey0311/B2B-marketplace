/// Immutable API domain models shared across Buyer and Supplier/Driver Flutter apps.
class UserProfile {
  const UserProfile({
    required this.id,
    required this.fullName,
    required this.role,
    required this.language,
    this.phone,
    this.email,
    this.buyerOrgId,
    this.supplierOrgId,
  });

  final int id;
  final String fullName;
  final String role;
  final String language;
  final String? phone;
  final String? email;
  final int? buyerOrgId;
  final int? supplierOrgId;

  factory UserProfile.fromJson(Map<String, dynamic> json) => UserProfile(
        id: (json['id'] as num).toInt(),
        fullName: json['full_name'] as String? ?? 'Member',
        role: json['role'] as String? ?? 'buyer',
        language: json['language'] as String? ?? 'en',
        phone: json['phone'] as String?,
        email: json['email'] as String?,
        buyerOrgId: (json['buyer_org_id'] as num?)?.toInt(),
        supplierOrgId: (json['supplier_org_id'] as num?)?.toInt(),
      );
}

class OfferModel {
  const OfferModel({
    required this.id,
    required this.supplierOrgId,
    required this.supplierName,
    required this.isFirstParty,
    required this.pricePaise,
    required this.moq,
    required this.stockQty,
    required this.leadHours,
    required this.deliveryAvailable,
    required this.pickupAvailable,
    this.mrpPaise,
    this.avgRating = 0,
    this.sku = '',
  });

  final int id;
  final int supplierOrgId;
  final String supplierName;
  final bool isFirstParty;
  final int pricePaise;
  final int? mrpPaise;
  final int moq;
  final int stockQty;
  final int leadHours;
  final bool deliveryAvailable;
  final bool pickupAvailable;
  final double avgRating;
  final String sku;

  factory OfferModel.fromJson(Map<String, dynamic> json) => OfferModel(
        id: (json['id'] as num).toInt(),
        supplierOrgId: (json['supplier_org_id'] as num).toInt(),
        supplierName: json['supplier_name'] as String? ?? 'Supplier',
        isFirstParty: json['is_first_party'] == 1 || json['is_first_party'] == true,
        pricePaise: (json['price_paise'] as num).toInt(),
        mrpPaise: (json['mrp_paise'] as num?)?.toInt(),
        moq: (json['moq'] as num?)?.toInt() ?? 1,
        stockQty: (json['stock_qty'] as num?)?.toInt() ?? 0,
        leadHours: (json['lead_hours'] as num?)?.toInt() ?? 18,
        deliveryAvailable: json['delivery_available'] == 1 || json['delivery_available'] == true,
        pickupAvailable: json['pickup_available'] == 1 || json['pickup_available'] == true,
        avgRating: (json['avg_rating'] as num?)?.toDouble() ?? 0,
        sku: json['sku'] as String? ?? '',
      );
}

class CatalogItemModel {
  const CatalogItemModel({
    required this.id,
    required this.listingType,
    required this.titleEn,
    required this.titleHi,
    required this.brand,
    required this.hsnCode,
    required this.gstRateBps,
    required this.packSize,
    required this.emoji,
    required this.sellerCount,
    required this.hasFirstParty,
    required this.buyBoxOffer,
    this.masterProductId,
  });

  final String id;
  final String listingType;
  final int? masterProductId;
  final String titleEn;
  final String titleHi;
  final String brand;
  final String hsnCode;
  final int gstRateBps;
  final String packSize;
  final String emoji;
  final int sellerCount;
  final bool hasFirstParty;
  final OfferModel buyBoxOffer;

  factory CatalogItemModel.fromJson(Map<String, dynamic> json) => CatalogItemModel(
        id: json['id'] as String,
        listingType: json['listing_type'] as String? ?? 'master',
        masterProductId: (json['master_product_id'] as num?)?.toInt(),
        titleEn: json['title_en'] as String? ?? '',
        titleHi: json['title_hi'] as String? ?? '',
        brand: json['brand'] as String? ?? '',
        hsnCode: json['hsn_code'] as String? ?? '',
        gstRateBps: (json['gst_rate_bps'] as num?)?.toInt() ?? 0,
        packSize: json['pack_size'] as String? ?? '',
        emoji: json['emoji'] as String? ?? '📦',
        sellerCount: (json['seller_count'] as num?)?.toInt() ?? 1,
        hasFirstParty: json['has_first_party'] == true,
        buyBoxOffer: OfferModel.fromJson(json['buy_box_offer'] as Map<String, dynamic>),
      );
}

class OrderModel {
  const OrderModel({
    required this.id,
    required this.poNumber,
    required this.buyerName,
    required this.supplierName,
    required this.fulfillmentMode,
    required this.slotLabel,
    required this.status,
    required this.paymentMethod,
    required this.totalPaise,
    required this.balanceDuePaise,
    required this.handoverOtp,
    required this.destinationAddress,
    this.dockInstructions = '',
    this.pickupBayInstructions = '',
    this.grnShortNote = '',
  });

  final int id;
  final String poNumber;
  final String buyerName;
  final String supplierName;
  final String fulfillmentMode;
  final String slotLabel;
  final String status;
  final String paymentMethod;
  final int totalPaise;
  final int balanceDuePaise;
  final String handoverOtp;
  final String destinationAddress;
  final String dockInstructions;
  final String pickupBayInstructions;
  final String grnShortNote;

  factory OrderModel.fromJson(Map<String, dynamic> json) => OrderModel(
        id: (json['id'] as num).toInt(),
        poNumber: json['po_number'] as String? ?? '',
        buyerName: json['buyer_name'] as String? ?? '',
        supplierName: json['supplier_name'] as String? ?? '',
        fulfillmentMode: json['fulfillment_mode'] as String? ?? 'delivery',
        slotLabel: json['slot_label'] as String? ?? '',
        status: json['status'] as String? ?? 'placed',
        paymentMethod: json['payment_method'] as String? ?? 'upi',
        totalPaise: (json['total_paise'] as num?)?.toInt() ?? 0,
        balanceDuePaise: (json['balance_due_paise'] as num?)?.toInt() ?? 0,
        handoverOtp: json['handover_otp_plain'] as String? ?? '',
        destinationAddress: json['destination_address'] as String? ?? '',
        dockInstructions: json['dock_instructions'] as String? ?? '',
        pickupBayInstructions: json['pickup_bay_instructions'] as String? ?? '',
        grnShortNote: json['grn_short_note'] as String? ?? '',
      );
}

class NavigationModel {
  const NavigationModel({
    required this.orderId,
    required this.ctaLabel,
    required this.etaLabel,
    required this.instructions,
    required this.googleMapsDirectionsUrl,
    required this.originLabel,
    required this.destinationLabel,
  });

  final int orderId;
  final String ctaLabel;
  final String etaLabel;
  final String instructions;
  final String googleMapsDirectionsUrl;
  final String originLabel;
  final String destinationLabel;

  factory NavigationModel.fromJson(Map<String, dynamic> json) => NavigationModel(
        orderId: (json['order_id'] as num).toInt(),
        ctaLabel: json['cta_label'] as String? ?? 'Open Google Maps',
        etaLabel: json['eta_label'] as String? ?? '',
        instructions: json['instructions'] as String? ?? '',
        googleMapsDirectionsUrl: json['google_maps_directions_url'] as String? ?? '',
        originLabel: (json['origin'] as Map<String, dynamic>?)?['label'] as String? ?? '',
        destinationLabel: (json['destination'] as Map<String, dynamic>?)?['label'] as String? ?? '',
      );
}
