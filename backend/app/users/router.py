from fastapi import APIRouter, Depends, HTTPException, status

from app.auth.dependencies import get_current_user
from app.db.supabase import get_admin, get_supabase
from app.schemas import MessageResponse, UserProfileResponse, UserProfileUpdate

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me", response_model=UserProfileResponse)
def get_my_profile(
    current_user: dict = Depends(get_current_user),
    supabase=Depends(get_supabase),
):
    """Get the current authenticated user's profile."""
    resp = supabase.table("profiles").select("*").eq("id", current_user["id"]).execute()
    if not resp.data:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User profile not found")
    return {**resp.data[0], "email": current_user["email"]}


@router.put("/me", response_model=UserProfileResponse)
def update_my_profile(
    profile_update: UserProfileUpdate,
    current_user: dict = Depends(get_current_user),
    supabase=Depends(get_supabase),
):
    """Update the provided fields of the current user's profile."""
    update_data = profile_update.model_dump(exclude_none=True)
    if not update_data:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No fields to update")

    resp = (
        supabase.table("profiles")
        .update(update_data)
        .eq("id", current_user["id"])
        .execute()
    )
    if not resp.data:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Profile not found")
    return {**resp.data[0], "email": current_user["email"]}


@router.delete("/me", response_model=MessageResponse)
def delete_my_account(current_user: dict = Depends(get_current_user)):
    """
    Permanently delete the account. Foreign keys cascade to the profile,
    projects, threads and chats.
    """
    get_admin().auth.admin.delete_user(current_user["id"])
    return MessageResponse(message="Account deleted")
